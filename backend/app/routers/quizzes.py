import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import Course, Quiz, QuizQuestion, User, CourseMember
from ..schemas import QuizGenerateRequest, QuizSubmitRequest
from ..security import get_current_user, require_roles
from ..services.ollama_client import OllamaClient, OllamaUnavailable
from ..services.rag import retrieve_chunks
from ..services.scoring import submit_quiz, course_progress, course_class_progress

router = APIRouter(tags=["Quiz et progression"])


def _quiz_or_404(db: Session, quiz_id: str) -> Quiz:
    quiz = db.query(Quiz).options(selectinload(Quiz.questions)).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(404, "Quiz introuvable")
    return quiz


@router.post("/courses/{course_id}/quizzes/generate", status_code=201)
def generate_quiz(course_id: str, payload: QuizGenerateRequest, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role != "admin" and course.created_by != user.id:
        member = db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id, CourseMember.role == "editor").first()
        if not member:
            raise HTTPException(403, "Seul un responsable éditeur du cours peut générer ce quiz.")
    # The generator runs under a teacher/admin account: never use that
    # account's personal quiz history as the adaptation signal. Use the
    # anonymized results of actual student attempts in this course instead.
    class_progress = course_class_progress(db, course_id)
    weak_topics = class_progress["weak_topics"]
    query = f"{course.title} {course.subject} {payload.difficulty} quiz"
    if weak_topics:
        query += " notions à retravailler : " + ", ".join(weak_topics)
    chunks = retrieve_chunks(db, course_id, query, top_k=12)
    if not chunks:
        raise HTTPException(400, "Aucun document disponible. Importe d'abord un PDF pour générer un quiz fondé sur les sources.")
    source_context = "\n\n".join(f"[Document, page {c['page_number']}] {c['content']}" for c in chunks)
    system = "Tu conçois des évaluations fiables. N'utilise que les sources. Réponds en JSON strict : {title: string, questions: [{prompt: string, choices: [3 à 5 choix distincts], correct_index: entier indexé à partir de 0, explanation: string, topic: string, source_reference: string}]}. Une seule bonne réponse par question. Chaque question doit être distincte, vérifiable dans les extraits et liée à une référence de page lorsque celle-ci est disponible. Pas de question ambiguë."
    insufficient_topics = class_progress["insufficient_sample_topics"]
    user_prompt = (
        f"Génère {payload.count} questions de difficulté {payload.difficulty} en français pour le cours {course.title}. "
        f"Priorise uniquement les notions fragiles confirmées par au moins {class_progress['adaptation_min_learners']} apprenants actifs : "
        f"{', '.join(weak_topics) or 'aucune notion fragile confirmée'}. "
        f"Échantillon trop faible pour conclure sur : {', '.join(insufficient_topics) or 'aucune'}. "
        "Ne présente pas une notion à faible effectif comme une faiblesse collective.\nSOURCES:\n" + source_context
    )
    try:
        raw = OllamaClient().chat([{"role": "system", "content": system}, {"role": "user", "content": user_prompt}], json_mode=True, temperature=0.2)
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("La réponse du modèle doit être un objet JSON.")
        questions = data.get("questions")
        if not isinstance(questions, list) or len(questions) < payload.count:
            raise ValueError(f"Le modèle a généré {len(questions) if isinstance(questions, list) else 0} question(s), alors que {payload.count} sont demandées.")
    except (OllamaUnavailable, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(503, f"Génération de quiz impossible : {exc}")

    validated_questions = []
    seen_prompts = set()
    for item in questions:
        if len(validated_questions) >= payload.count:
            break
        if not isinstance(item, dict):
            continue
        prompt = item.get("prompt")
        choices = item.get("choices")
        correct_index = item.get("correct_index")
        if not isinstance(prompt, str) or not prompt.strip():
            continue
        if not isinstance(choices, list) or not (3 <= len(choices) <= 5):
            continue
        clean_choices = [choice.strip() for choice in choices if isinstance(choice, str) and choice.strip()]
        if len(clean_choices) != len(choices) or len({choice.casefold() for choice in clean_choices}) != len(clean_choices):
            continue
        if isinstance(correct_index, bool) or not isinstance(correct_index, int) or not (0 <= correct_index < len(clean_choices)):
            continue
        normalized_prompt = " ".join(prompt.casefold().split())
        if normalized_prompt in seen_prompts:
            continue
        seen_prompts.add(normalized_prompt)
        validated_questions.append({
            "prompt": prompt.strip()[:2000],
            "choices": clean_choices,
            "correct_index": correct_index,
            "explanation": str(item.get("explanation") or "")[:4000],
            "topic": str(item.get("topic") or "Général")[:180],
            "source_reference": str(item.get("source_reference") or "")[:255],
        })

    if len(validated_questions) < payload.count:
        raise HTTPException(502, f"Le modèle n'a fourni que {len(validated_questions)} question(s) valides sur {payload.count}. Aucun quiz n'a été enregistré. Réessaie avec une consigne différente.")

    quiz = Quiz(course_id=course_id, title=str(data.get("title") or f"Quiz — {course.title}")[:240], threshold=70, created_by=user.id)
    db.add(quiz)
    db.flush()
    for item in validated_questions:
        db.add(QuizQuestion(quiz_id=quiz.id, prompt=item["prompt"], choices=item["choices"], correct_index=item["correct_index"], explanation=item["explanation"], topic=item["topic"], source_reference=item["source_reference"]))
    db.commit()
    return {
        "id": quiz.id,
        "title": quiz.title,
        "questions_count": len(validated_questions),
        "threshold": quiz.threshold,
        "targeted_weak_topics": weak_topics,
        "adaptation_basis": {
            "learners_with_attempts": class_progress["learners_with_attempts"],
            "attempts_count": class_progress["attempts_count"],
            "average_score_percent": class_progress["average_score_percent"],
            "adaptation_min_learners": class_progress["adaptation_min_learners"],
            "insufficient_sample_topics": class_progress["insufficient_sample_topics"],
        },
    }


@router.get("/courses/{course_id}/quizzes")
def list_quizzes(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    quizzes = db.query(Quiz).filter(Quiz.course_id == course_id, Quiz.status == "published").order_by(Quiz.created_at.desc()).all()
    return [{"id": q.id, "title": q.title, "threshold": q.threshold, "questions_count": len(q.questions), "created_at": q.created_at.isoformat()} for q in quizzes]


@router.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    quiz = _quiz_or_404(db, quiz_id)
    course = db.get(Course, quiz.course_id)
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == quiz.course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    # Important: correct answers and explanations remain server-side until the attempt is submitted.
    return {"id": quiz.id, "course_id": quiz.course_id, "title": quiz.title, "threshold": quiz.threshold,
            "questions": [{"id": q.id, "prompt": q.prompt, "choices": q.choices, "topic": q.topic} for q in quiz.questions]}


@router.post("/quizzes/{quiz_id}/submit")
def submit(quiz_id: str, payload: QuizSubmitRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    quiz = _quiz_or_404(db, quiz_id)
    course = db.get(Course, quiz.course_id)
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == quiz.course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    try:
        return submit_quiz(db, quiz, user.id, [a.model_dump() for a in payload.answers])
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/courses/{course_id}/progress")
def progress(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id and not db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == user.id).first():
        raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    return course_progress(db, course_id, user.id)


@router.get("/courses/{course_id}/progress/class")
def class_progress(course_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role != "admin" and course.created_by != user.id:
        member = db.query(CourseMember).filter(
            CourseMember.course_id == course_id,
            CourseMember.user_id == user.id,
            CourseMember.role.in_(["editor", "reviewer"]),
        ).first()
        if not member:
            raise HTTPException(403, "Tu n'as pas accès au suivi collectif de ce cours.")
    return course_class_progress(db, course_id)
