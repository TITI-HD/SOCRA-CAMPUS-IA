"""Seed the SIGEC pilot course and its source-validated 15-question quiz."""
import json
from pathlib import Path

from sqlalchemy.orm import selectinload

from .config import settings
from .db import SessionLocal, init_db
from .models import Course, Quiz, QuizQuestion, User


def main() -> None:
    init_db()
    source = Path(__file__).resolve().parent / "resources" / "SIGEC_QCM_15_corrige.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    with SessionLocal() as db:
        admin = db.query(User).filter(User.email == settings.bootstrap_admin_email.strip().lower()).first()
        if not admin:
            raise SystemExit("Administrateur absent. Démarre l'API avec BOOTSTRAP_ADMIN_EMAIL/PASSWORD, puis relance ce seed.")
        course = db.query(Course).filter(Course.title == "SIGEC — Déploiement automatisé").first()
        if not course:
            course = Course(
                title="SIGEC — Déploiement automatisé",
                subject="Infrastructure / DevOps",
                description="Cours pilote issu du cahier pédagogique et du mémo de déploiement fournis.",
                status="published",
                created_by=admin.id,
            )
            db.add(course)
            db.flush()
        quiz = db.query(Quiz).options(selectinload(Quiz.questions)).filter(Quiz.course_id == course.id, Quiz.title == data["title"]).first()
        if not quiz:
            quiz = Quiz(course_id=course.id, title=data["title"], threshold=80, created_by=admin.id, status="published")
            db.add(quiz)
            db.flush()
            for item in data["questions"]:
                labels = list(item["choices"].keys())
                correct_index = labels.index(item["correctAnswer"])
                db.add(QuizQuestion(
                    quiz_id=quiz.id,
                    prompt=item["question"],
                    choices=[item["choices"][key] for key in labels],
                    correct_index=correct_index,
                    explanation=item["justification"],
                    topic=_topic(item["question"]),
                    source_reference=item.get("reference", data.get("source", "")),
                ))
        db.commit()
        print(f"Cours prêt : {course.id} — {course.title}")
        print(f"QCM prêt : {quiz.id} — {len(data['questions'])} questions — seuil 80% (12/15)")


def _topic(question: str) -> str:
    q = question.lower()
    if any(k in q for k in ("ansible", "hôte", "host", "connexion", "variables", "inventaire", "wireguard")):
        return "Préparation Ansible"
    if any(k in q for k in ("docker", "images")):
        return "Images Docker"
    if any(k in q for k in ("jenkins", "pipeline", "build", "paramètre", "option", "force_update", "environnement")):
        return "Pipeline Jenkins"
    return "Déploiement SIGEC"


if __name__ == "__main__":
    main()
