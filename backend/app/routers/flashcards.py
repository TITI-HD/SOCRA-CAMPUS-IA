import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Course, CourseMember, Flashcard, FlashcardProgress, User
from ..schemas import FlashcardGenerateRequest, FlashcardReviewRequest
from ..security import get_current_user, require_roles
from ..services.ollama_client import OllamaClient, OllamaUnavailable
from ..services.rag import retrieve_chunks

router = APIRouter(tags=["Cartes mémoire et répétition espacée"])


def _course_for_flashcards(db: Session, course_id: str, user: User) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role == "teacher" and course.created_by != user.id:
        member = db.query(CourseMember).filter(
            CourseMember.course_id == course_id,
            CourseMember.user_id == user.id,
        ).first()
        if not member:
            raise HTTPException(403, "Tu n'as pas accès à ce cours.")
    return course


def _can_generate(db: Session, course: Course, user: User) -> bool:
    if user.role == "admin" or course.created_by == user.id:
        return True
    member = db.query(CourseMember).filter(
        CourseMember.course_id == course.id,
        CourseMember.user_id == user.id,
        CourseMember.role == "editor",
    ).first()
    return member is not None


@router.post("/courses/{course_id}/flashcards/generate", status_code=201)
def generate_flashcards(
    course_id: str,
    payload: FlashcardGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "teacher")),
):
    course = _course_for_flashcards(db, course_id, user)
    if not _can_generate(db, course, user):
        raise HTTPException(403, "Seul un responsable éditeur peut générer des cartes mémoire.")
    chunks = retrieve_chunks(db, course_id, f"{course.title} {course.subject} définitions notions clés", top_k=20)
    if not chunks:
        raise HTTPException(400, "Ajoute d'abord un PDF avec du texte exploitable dans ce cours.")
    source_context = "\n\n".join(
        f"[Document, page {chunk['page_number']}] {chunk['content']}" for chunk in chunks
    )
    system = (
        "Tu es un concepteur pédagogique. Crée des cartes mémoire utiles à la mémorisation active. "
        "Utilise uniquement les extraits. Réponds en JSON strict avec title et cards; chaque carte "
        "contient front, back, topic et source_reference. Le recto pose une seule question claire; "
        "le verso donne une réponse courte mais suffisante."
    )
    prompt = (
        f"Crée exactement {payload.count} cartes mémoire en français pour {course.title}. "
        f"Évite les doublons et couvre les notions importantes.\nSOURCES:\n{source_context}"
    )
    try:
        raw = OllamaClient().chat(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            json_mode=True,
            temperature=0.2,
        )
        data = json.loads(raw)
        cards = data.get("cards") if isinstance(data, dict) else None
        if not isinstance(cards, list):
            raise ValueError("Le modèle n'a pas renvoyé de liste de cartes.")
    except (OllamaUnavailable, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(503, f"Génération des cartes impossible : {exc}") from exc

    prepared = []
    seen = set()
    for item in cards:
        if not isinstance(item, dict):
            continue
        front, back = item.get("front"), item.get("back")
        if not isinstance(front, str) or not front.strip() or not isinstance(back, str) or not back.strip():
            continue
        signature = " ".join(front.casefold().split())
        if signature in seen:
            continue
        seen.add(signature)
        prepared.append({
            "front": front.strip()[:3000],
            "back": back.strip()[:6000],
            "topic": str(item.get("topic") or "Général")[:180],
            "source_reference": str(item.get("source_reference") or "")[:255],
        })
        if len(prepared) >= payload.count:
            break
    if len(prepared) < payload.count:
        raise HTTPException(502, f"Seulement {len(prepared)} carte(s) valide(s) sur {payload.count}. Aucune carte n'a été enregistrée.")

    records = [Flashcard(course_id=course_id, created_by=user.id, **item) for item in prepared]
    db.add_all(records)
    db.commit()
    return {"created": len(records), "cards": [{"id": card.id, "front": card.front, "topic": card.topic, "source_reference": card.source_reference} for card in records]}


@router.get("/courses/{course_id}/flashcards/due")
def due_flashcards(
    course_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _course_for_flashcards(db, course_id, user)
    now = datetime.now(timezone.utc)
    rows = (
        db.query(Flashcard, FlashcardProgress)
        .outerjoin(
            FlashcardProgress,
            (FlashcardProgress.flashcard_id == Flashcard.id)
            & (FlashcardProgress.student_id == user.id),
        )
        .filter(
            Flashcard.course_id == course_id,
            Flashcard.active.is_(True),
            or_(FlashcardProgress.id.is_(None), FlashcardProgress.due_at <= now),
        )
        .order_by(FlashcardProgress.due_at.asc(), Flashcard.created_at.asc())
        .limit(limit)
        .all()
    )
    return [{
        "id": card.id,
        "front": card.front,
        "back": card.back,
        "topic": card.topic,
        "source_reference": card.source_reference,
        "repetitions": progress.repetitions if progress else 0,
        "interval_days": progress.interval_days if progress else 0,
        "due_at": progress.due_at.isoformat() if progress else None,
    } for card, progress in rows]


@router.post("/flashcards/{flashcard_id}/review")
def review_flashcard(
    flashcard_id: str,
    payload: FlashcardReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = db.get(Flashcard, flashcard_id)
    if not card or not card.active:
        raise HTTPException(404, "Carte mémoire introuvable.")
    _course_for_flashcards(db, card.course_id, user)
    progress = db.query(FlashcardProgress).filter(
        FlashcardProgress.flashcard_id == card.id,
        FlashcardProgress.student_id == user.id,
    ).first()
    if not progress:
        progress = FlashcardProgress(
            flashcard_id=card.id,
            student_id=user.id,
            repetitions=0,
            ease_factor=2.5,
            interval_days=0,
        )
        db.add(progress)
        db.flush()

    quality = payload.quality
    now = datetime.now(timezone.utc)
    ease = progress.ease_factor or 2.5
    if quality < 3:
        progress.repetitions = 0
        progress.interval_days = 1
    else:
        if progress.repetitions == 0:
            progress.interval_days = 1
        elif progress.repetitions == 1:
            progress.interval_days = 6
        else:
            progress.interval_days = max(1, round(progress.interval_days * ease))
        progress.repetitions += 1
    progress.ease_factor = max(1.3, ease + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    progress.last_reviewed_at = now
    progress.last_quality = quality
    progress.due_at = now + timedelta(days=progress.interval_days)
    db.commit()
    return {
        "flashcard_id": card.id,
        "repetitions": progress.repetitions,
        "interval_days": progress.interval_days,
        "ease_factor": round(progress.ease_factor, 2),
        "due_at": progress.due_at.isoformat(),
    }
