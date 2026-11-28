from collections import defaultdict
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..models import Quiz, QuizAttempt, QuizAnswer, QuizQuestion, MasteryEvent, User
from ..config import settings


def submit_quiz(db: Session, quiz, student_id: str, answers: list[dict]) -> dict:
    by_id = {q.id: q for q in quiz.questions}
    received = {a["question_id"]: a["selected_index"] for a in answers}
    if len(received) != len(answers):
        raise ValueError("Une question ne peut recevoir qu'une seule réponse.")
    if set(received) - set(by_id):
        raise ValueError("Une réponse fait référence à une question qui n'appartient pas à ce quiz.")
    if set(received) != set(by_id):
        raise ValueError("Toutes les questions doivent recevoir exactement une réponse.")
    for question_id, selected in received.items():
        if selected < 0 or selected >= len(by_id[question_id].choices):
            raise ValueError("Une réponse sélectionnée ne correspond à aucune option du quiz.")

    previous_wrong_topics = set()
    previous_attempts = db.query(QuizAttempt).filter(
        QuizAttempt.quiz_id == quiz.id, QuizAttempt.student_id == student_id
    ).all()
    for old in previous_attempts:
        for old_answer in old.answers:
            if not old_answer.is_correct:
                question = by_id.get(old_answer.question_id)
                if question:
                    previous_wrong_topics.add(question.topic)

    score = sum(1 for qid, selected in received.items() if selected == by_id[qid].correct_index)
    total = len(quiz.questions)
    percent = round(score * 100 / total, 2) if total else 0.0
    attempt = QuizAttempt(quiz_id=quiz.id, student_id=student_id, score=score, total=total, score_percent=percent)
    db.add(attempt)
    db.flush()

    corrections = []
    recovered_topics = set()
    wrong_topics = []
    for question_id, selected in received.items():
        question = by_id[question_id]
        correct = selected == question.correct_index
        db.add(QuizAnswer(attempt_id=attempt.id, question_id=question.id, selected_index=selected, is_correct=correct))
        corrections.append({
            "question_id": question.id,
            "prompt": question.prompt,
            "selected_index": selected,
            "correct_index": question.correct_index,
            "is_correct": correct,
            "explanation": question.explanation,
            "topic": question.topic,
            "source_reference": question.source_reference,
        })
        if not correct:
            wrong_topics.append(question.topic)
        elif question.topic in previous_wrong_topics:
            recovered_topics.add(question.topic)

    # SOCRA PM use the scoring events documented in its reference prompt:
    # +20 PM when an active-recall quiz is passed, +20 PM for correcting a previously weak topic.
    if percent >= quiz.threshold:
        db.add(MasteryEvent(course_id=quiz.course_id, student_id=student_id, points=20, reason="Rappel actif réussi", topic="Général"))
    for topic in sorted(recovered_topics):
        db.add(MasteryEvent(course_id=quiz.course_id, student_id=student_id, points=20, reason="Erreur repérée puis corrigée", topic=topic))

    db.commit()
    return {
        "attempt_id": attempt.id,
        "score": score,
        "total": total,
        "score_percent": percent,
        "passed": percent >= quiz.threshold,
        "wrong_topics": sorted(set(wrong_topics)),
        "recovered_topics": sorted(recovered_topics),
        "corrections": corrections,
    }


def course_progress(db: Session, course_id: str, student_id: str) -> dict:
    # Load attempts only for quizzes in this course.
    from ..models import Quiz
    course_quiz_ids = [q.id for q in db.query(Quiz).filter(Quiz.course_id == course_id).all()]
    attempts = db.query(QuizAttempt).filter(QuizAttempt.student_id == student_id, QuizAttempt.quiz_id.in_(course_quiz_ids)).all() if course_quiz_ids else []
    question_ids = {q.id for q in db.query(QuizQuestion).join(Quiz).filter(Quiz.course_id == course_id).all()}
    attempts_by_id = {a.id: a for a in attempts}
    topic_counts = defaultdict(lambda: {"correct": 0, "total": 0})
    for answer in db.query(QuizAnswer).filter(QuizAnswer.attempt_id.in_(list(attempts_by_id))).all() if attempts_by_id else []:
        question = db.get(QuizQuestion, answer.question_id)
        if question and question.id in question_ids:
            topic_counts[question.topic]["total"] += 1
            topic_counts[question.topic]["correct"] += int(answer.is_correct)
    weak = [topic for topic, counts in topic_counts.items() if counts["total"] and counts["correct"] / counts["total"] < 0.6]
    strong = [topic for topic, counts in topic_counts.items() if counts["total"] and counts["correct"] / counts["total"] >= 0.8]
    pm = sum(event.points for event in db.query(MasteryEvent).filter(MasteryEvent.course_id == course_id, MasteryEvent.student_id == student_id).all())
    return {
        "attempts": [{"id": a.id, "score": a.score, "total": a.total, "score_percent": a.score_percent, "submitted_at": a.submitted_at.isoformat()} for a in attempts],
        "topic_accuracy": {topic: {**counts, "percent": round(counts["correct"] * 100 / counts["total"], 1)} for topic, counts in topic_counts.items()},
        "weak_topics": sorted(weak),
        "strong_topics": sorted(strong),
        "mastery_points": pm,
    }



def course_class_progress(db: Session, course_id: str) -> dict:
    """Compute cohort mastery without letting prolific learners dominate.

    For each learner and quiz, only the latest attempt is used. Topic mastery is
    first averaged within each learner, then across learners (equal learner
    weighting). Topics are only used to adapt a shared quiz when the minimum
    cohort sample configured for this installation is reached.
    """
    latest_attempts = (
        db.query(
            QuizAttempt.id.label("attempt_id"),
            QuizAttempt.student_id.label("student_id"),
            QuizAttempt.score_percent.label("score_percent"),
            func.row_number().over(
                partition_by=(QuizAttempt.quiz_id, QuizAttempt.student_id),
                order_by=(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc()),
            ).label("attempt_rank"),
        )
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .join(User, User.id == QuizAttempt.student_id)
        .filter(Quiz.course_id == course_id, User.role == "student", User.active.is_(True))
        .subquery()
    )
    latest = latest_attempts.c.attempt_rank == 1

    learner_topic_rows = (
        db.query(
            latest_attempts.c.student_id,
            QuizQuestion.topic,
            func.count(QuizAnswer.id).label("answer_count"),
            func.sum(case((QuizAnswer.is_correct.is_(True), 1), else_=0)).label("correct_count"),
        )
        .join(QuizAnswer, QuizAnswer.attempt_id == latest_attempts.c.attempt_id)
        .join(QuizQuestion, QuizQuestion.id == QuizAnswer.question_id)
        .filter(latest)
        .group_by(latest_attempts.c.student_id, QuizQuestion.topic)
        .all()
    )

    per_topic: dict[str, list[tuple[int, int, float]]] = defaultdict(list)
    for _student_id, topic, answer_count, correct_count in learner_topic_rows:
        total = int(answer_count or 0)
        correct = int(correct_count or 0)
        if total > 0:
            per_topic[topic or "Général"].append((correct, total, correct / total))

    min_learners = max(1, int(settings.class_adaptation_min_learners))
    weak_threshold = max(0.0, min(100.0, float(settings.class_topic_weak_threshold)))
    topic_accuracy: dict[str, dict] = {}
    weak_topics: list[str] = []
    insufficient_sample_topics: list[str] = []
    for topic, learner_metrics in per_topic.items():
        learner_count = len(learner_metrics)
        correct = sum(item[0] for item in learner_metrics)
        total = sum(item[1] for item in learner_metrics)
        # Equal weighting per learner avoids one student with many questions
        # or attempts dominating the classroom's measured mastery.
        mean_percent = sum(item[2] for item in learner_metrics) / learner_count * 100
        topic_accuracy[topic] = {
            "correct": correct,
            "total": total,
            "percent": round(mean_percent, 1),
            "learners": learner_count,
            "sample_sufficient": learner_count >= min_learners,
        }
        if learner_count >= min_learners and mean_percent < weak_threshold:
            weak_topics.append(topic)
        elif learner_count < min_learners:
            insufficient_sample_topics.append(topic)

    latest_score_rows = (
        db.query(latest_attempts.c.student_id, latest_attempts.c.score_percent)
        .filter(latest)
        .all()
    )
    scores_by_learner: dict[str, list[float]] = defaultdict(list)
    for learner_id, score_percent in latest_score_rows:
        scores_by_learner[learner_id].append(float(score_percent or 0.0))
    learner_averages = [sum(values) / len(values) for values in scores_by_learner.values() if values]

    raw_attempt_count = (
        db.query(func.count(QuizAttempt.id))
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .join(User, User.id == QuizAttempt.student_id)
        .filter(Quiz.course_id == course_id, User.role == "student", User.active.is_(True))
        .scalar()
    )
    learners_count = len(scores_by_learner)
    latest_count = len(latest_score_rows)
    average_score = sum(learner_averages) / len(learner_averages) if learner_averages else 0.0
    return {
        "learners_with_attempts": learners_count,
        "attempts_count": int(raw_attempt_count or 0),
        "latest_attempts_count": latest_count,
        "average_score_percent": round(average_score, 1),
        "topic_accuracy": topic_accuracy,
        "weak_topics": sorted(weak_topics),
        "insufficient_sample_topics": sorted(insufficient_sample_topics),
        "adaptation_min_learners": min_learners,
        "weak_threshold_percent": weak_threshold,
        "strong_topics": sorted(
            topic for topic, values in topic_accuracy.items()
            if values["learners"] >= min_learners and values["percent"] >= 80
        ),
    }
