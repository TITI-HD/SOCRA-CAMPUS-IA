from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Course, User, LearnerNote, Quiz, QuizAttempt, QuizAnswer, QuizQuestion, CourseMember
from ..schemas import TutorChatRequest
from ..security import get_current_user
from ..services.ollama_client import OllamaUnavailable
from ..services.socratic import answer_socratically
from ..services.ollama_client import OllamaClient
from ..services.rag import retrieve_chunks

router = APIRouter(prefix="/tutor", tags=["Tuteur SOCRA"])


@router.post("/chat")
def tutor_chat(payload: TutorChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, payload.course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course.id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    try:
        return answer_socratically(db, payload.course_id, user.id, payload.message, payload.session_id)
    except ValueError as exc:
        raise HTTPException(403, str(exc))
    except OllamaUnavailable as exc:
        raise HTTPException(503, f"Le tuteur local n'est pas prêt : {exc}")


@router.post("/study-guide/{course_id}")
def personalized_study_guide(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course.id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    notes = db.query(LearnerNote).filter(LearnerNote.course_id == course_id, LearnerNote.student_id == user.id).order_by(LearnerNote.updated_at.desc()).limit(8).all()
    wrong = db.query(QuizQuestion.topic).join(QuizAnswer, QuizAnswer.question_id == QuizQuestion.id).join(QuizAttempt, QuizAttempt.id == QuizAnswer.attempt_id).join(Quiz, Quiz.id == QuizAttempt.quiz_id).filter(Quiz.course_id == course_id, QuizAttempt.student_id == user.id, QuizAnswer.is_correct.is_(False)).all()
    weak_topics = list(dict.fromkeys(row[0] for row in wrong))
    context = retrieve_chunks(db, course_id, f"{course.title} {' '.join(weak_topics)}", top_k=10)
    if not context and not notes:
        raise HTTPException(400, "Ajoute un PDF au cours ou enregistre d'abord tes notes personnelles.")
    sources = "\n\n".join(f"[Document, page {c['page_number']}] {c['content']}" for c in context)
    note_text = "\n\n".join(f"[Note : {n.title}]\n{n.content}" for n in notes)
    system = "Tu es un ingénieur pédagogique. Crée une fiche/leçon de remédiation personnalisée, en français. Combine exclusivement les sources de cours fournies, les notes personnelles et la liste des notions où l'apprenant a fait des erreurs. N'invente pas les faits. Distingue clairement 'contenu établi par le PDF' et 'note personnelle'. Réponds en JSON strict avec title, objectives (liste), sections (liste {title, body}), recap, questions_de_reflexion (liste) et sources (liste)."
    prompt = f"Cours: {course.title}\nNotions fragiles d'après les erreurs: {', '.join(weak_topics) or 'aucune erreur recensée'}\nNOTES PERSONNELLES:\n{note_text}\nSOURCES PDF:\n{sources}"
    try:
        import json
        result = json.loads(OllamaClient().chat([{"role":"system","content":system},{"role":"user","content":prompt}], json_mode=True, temperature=0.2))
    except (OllamaUnavailable, ValueError) as exc:
        raise HTTPException(503, f"Création de la fiche personnalisée impossible : {exc}")
    return {"study_guide": result, "weak_topics": weak_topics, "sources": context, "based_on_notes": len(notes)}
