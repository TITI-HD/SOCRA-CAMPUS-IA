from pathlib import Path
from sqlalchemy.orm import Session

from ..models import TutorMessage, TutorSession, LearnerNote, QuizAttempt, QuizAnswer, QuizQuestion, Quiz
from .ollama_client import OllamaClient
from .rag import retrieve_chunks

PERSONA_PATH = Path(__file__).resolve().parents[1] / "prompts" / "socra_persona.md"


def _persona() -> str:
    return PERSONA_PATH.read_text(encoding="utf-8") if PERSONA_PATH.exists() else "Tu es SOCRA, un tuteur socratique bienveillant. Pose une seule question à la fois."


def answer_socratically(db: Session, course_id: str, student_id: str, message: str, session_id: str | None) -> dict:
    if session_id:
        session = db.get(TutorSession, session_id)
        if not session or session.course_id != course_id or session.student_id != student_id:
            raise ValueError("Session SOCRA introuvable ou non autorisée")
    else:
        session = TutorSession(course_id=course_id, student_id=student_id, title=message[:100])
        db.add(session)
        db.flush()

    history_rows = db.query(TutorMessage).filter(TutorMessage.session_id == session.id).order_by(TutorMessage.created_at.desc()).limit(8).all()
    history_rows.reverse()
    context = retrieve_chunks(db, course_id, message, top_k=5)
    learner_notes = db.query(LearnerNote).filter(LearnerNote.course_id == course_id, LearnerNote.student_id == student_id).order_by(LearnerNote.updated_at.desc()).limit(8).all()
    note_text = "\n\n".join(f"[NOTE PERSONNELLE : {note.title}]\n{note.content}" for note in learner_notes) or "Aucune note personnelle enregistrée."
    wrong_rows = db.query(QuizQuestion.topic).join(QuizAnswer, QuizAnswer.question_id == QuizQuestion.id).join(QuizAttempt, QuizAttempt.id == QuizAnswer.attempt_id).join(Quiz, Quiz.id == QuizAttempt.quiz_id).filter(Quiz.course_id == course_id, QuizAttempt.student_id == student_id, QuizAnswer.is_correct.is_(False)).order_by(QuizAttempt.submitted_at.desc()).limit(20).all()
    weak_topics = list(dict.fromkeys(row[0] for row in wrong_rows))[:8]
    error_text = ", ".join(weak_topics) if weak_topics else "Pas encore d'erreurs d'évaluation enregistrées."
    source_text = "\n\n".join(
        f"[SOURCE {i + 1} | {item['citation']} | chunk {item['chunk_index']}]\n{item['content']}"
        for i, item in enumerate(context)
    ) or "Aucun passage de document n'a encore été indexé pour ce cours."

    system_prompt = f"""{_persona()}

MISSION DANS CETTE PLATEFORME
- Le corpus fourni ci-dessous est la source prioritaire. N'invente aucune prescription, date, commande, valeur ou fait absent des documents.
- Si le corpus ne permet pas de répondre, dis exactement que l'information n'est pas établie par les documents, puis indique ce qu'il faudrait vérifier.
- Pour chaque fait documentaire, ajoute une référence courte au format [Document, page N].
- Une réponse courte, une seule question de relance. Ne révèle pas de corrigé de quiz avant sa soumission.
- Utilise les erreurs déjà commises comme pistes de remédiation, sans humilier l'apprenant.

EXTRAITS RÉCUPÉRÉS
{source_text}

NOTES PERSONNELLES DE L'APPRENANT (privées à cet apprenant)
{note_text}

NOTIONS SUR LESQUELLES L'APPRENANT A DÉJÀ FAIT DES ERREURS
{error_text}
"""
    messages = [{"role": "system", "content": system_prompt}]
    for item in history_rows:
        if item.role in {"user", "assistant"}:
            messages.append({"role": item.role, "content": item.content})
    messages.append({"role": "user", "content": message})
    response = OllamaClient().chat(messages, temperature=0.35)

    db.add(TutorMessage(session_id=session.id, role="user", content=message, source_references=[]))
    db.add(TutorMessage(session_id=session.id, role="assistant", content=response, source_references=context))
    db.commit()
    return {"session_id": session.id, "reply": response, "sources": context}
