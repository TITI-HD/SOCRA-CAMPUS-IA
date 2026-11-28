from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from ..db import get_db
from ..models import AuditLog, Course, Lesson, CourseDocument, User, CourseMember
from ..schemas import CourseCreate, CourseUpdate, LessonGenerateRequest, LessonUpdateRequest, CourseMemberCreate
from ..security import get_current_user, require_roles
from ..services.ollama_client import OllamaClient, OllamaUnavailable
from ..services.rag import retrieve_chunks

router = APIRouter(prefix="/courses", tags=["Cours et contenus"])


def _course_or_404(db: Session, course_id: str) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    return course


def _can_view(course: Course, user: User, db: Session):
    if user.role in {"admin", "student"} or (user.role == "teacher" and course.created_by == user.id):
        return
    member = db.query(CourseMember).filter(CourseMember.course_id == course.id, CourseMember.user_id == user.id).first()
    if member:
        return
    raise HTTPException(403, "Tu n'as pas accès à ce cours.")


def _can_manage(course: Course, user: User, db: Session, action: str = "edit"):
    if user.role == "admin" or (user.role == "teacher" and course.created_by == user.id):
        return
    membership = db.query(CourseMember).filter(CourseMember.course_id == course.id, CourseMember.user_id == user.id).first()
    allowed = membership and (membership.role == "editor" or (action == "review" and membership.role == "reviewer"))
    if allowed:
        return
    raise HTTPException(403, "Tu n'as pas les droits requis sur ce cours.")


@router.post("", status_code=201)
def create_course(payload: CourseCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = Course(title=payload.title.strip(), description=payload.description, subject=payload.subject, created_by=user.id)
    db.add(course)
    db.flush()
    db.add(AuditLog(actor_id=user.id, action="course.created", entity_type="course", entity_id=course.id, details={"title": course.title}))
    db.commit()
    db.refresh(course)
    return {"id": course.id, "title": course.title, "description": course.description, "subject": course.subject, "status": course.status, "version": course.version}


@router.get("")
def list_courses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Course).order_by(Course.updated_at.desc())
    if user.role == "teacher":
        member_course_ids = select(CourseMember.course_id).where(CourseMember.user_id == user.id)
        query = query.filter((Course.created_by == user.id) | (Course.id.in_(member_course_ids)))
    courses = query.all()
    return [{"id": c.id, "title": c.title, "description": c.description, "subject": c.subject, "status": c.status, "version": c.version, "updated_at": c.updated_at.isoformat()} for c in courses]


@router.get("/{course_id}")
def get_course(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = _course_or_404(db, course_id)
    _can_view(c, user, db)
    docs = db.query(CourseDocument).filter(CourseDocument.course_id == c.id).order_by(CourseDocument.created_at.desc()).all()
    lesson_query = db.query(Lesson).filter(Lesson.course_id == c.id)
    if user.role == "student":
        lesson_query = lesson_query.filter(Lesson.status == "published")
    lessons = lesson_query.order_by(Lesson.created_at.desc()).all()
    return {
        "id": c.id, "title": c.title, "description": c.description, "subject": c.subject,
        "status": c.status, "version": c.version, "created_by": c.created_by,
        "documents": [{"id": d.id, "filename": d.filename, "status": d.status, "page_count": d.page_count, "chunk_count": d.chunk_count, "version": d.version} for d in docs],
        "lessons": [{"id": l.id, "title": l.title, "status": l.status, "version": l.version} for l in lessons],
    }


@router.patch("/{course_id}")
def update_course(course_id: str, payload: CourseUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = _course_or_404(db, course_id)
    _can_manage(course, user, db)
    if payload.expected_version != course.version:
        raise HTTPException(409, "Le cours a été modifié par un autre responsable. Recharge la dernière version avant de réessayer.")
    for field in ("title", "description", "subject"):
        value = getattr(payload, field)
        if value is not None:
            setattr(course, field, value)
    course.version += 1
    course.updated_at = datetime.now(timezone.utc)
    db.add(AuditLog(actor_id=user.id, action="course.updated", entity_type="course", entity_id=course.id, details={"version": course.version}))
    db.commit()
    return {"id": course.id, "title": course.title, "version": course.version}


@router.post("/{course_id}/lessons/generate", status_code=201)
def generate_lesson(course_id: str, payload: LessonGenerateRequest, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = _course_or_404(db, course_id)
    _can_manage(course, user, db)
    chunks = retrieve_chunks(db, course_id, f"{course.title} {payload.instruction}", top_k=10)
    if not chunks:
        raise HTTPException(400, "Ajoute et indexe d'abord un PDF dans ce cours.")
    source_context = "\n\n".join(f"[page {c['page_number']}] {c['content']}" for c in chunks)
    system = "Tu es un ingénieur pédagogique. Rédige uniquement à partir des extraits fournis. Signale les lacunes documentaires. Réponds en JSON strict avec title, objectives (liste), sections (liste d'objets title/body), recap et source_notes."
    user_prompt = f"Cours: {course.title}\nMatière: {course.subject}\nInstruction: {payload.instruction}\nExtraits du corpus:\n{source_context}"
    try:
        raw = OllamaClient().chat([{"role": "system", "content": system}, {"role": "user", "content": user_prompt}], json_mode=True)
        import json
        content = json.loads(raw)
    except (OllamaUnavailable, ValueError) as exc:
        raise HTTPException(503, f"Génération impossible. Vérifie que le modèle Ollama est installé et démarré : {exc}")
    title = str(content.get("title") or course.title)[:240]
    objectives = content.get("objectives") if isinstance(content.get("objectives"), list) else []
    lesson = Lesson(course_id=course_id, title=title, objectives=objectives, content=content, status="draft", source_references=chunks, created_by=user.id)
    db.add(lesson)
    db.flush()
    db.add(AuditLog(actor_id=user.id, action="lesson.generated", entity_type="lesson", entity_id=lesson.id, details={"course_version": course.version}))
    db.commit()
    db.refresh(lesson)
    return {"id": lesson.id, "title": lesson.title, "objectives": lesson.objectives, "content": lesson.content, "status": lesson.status, "version": lesson.version, "sources": chunks}


@router.get("/{course_id}/lessons/{lesson_id}")
def get_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lesson = db.get(Lesson, lesson_id)
    if not lesson or lesson.course_id != course_id or (user.role == "student" and lesson.status != "published"):
        raise HTTPException(404, "Leçon introuvable")
    _can_view(_course_or_404(db, course_id), user, db)
    return {"id": lesson.id, "course_id": lesson.course_id, "title": lesson.title, "objectives": lesson.objectives, "content": lesson.content, "status": lesson.status, "version": lesson.version, "sources": lesson.source_references}


@router.patch("/{course_id}/lessons/{lesson_id}")
def update_lesson(course_id: str, lesson_id: str, payload: LessonUpdateRequest, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    lesson = db.get(Lesson, lesson_id)
    if not lesson or lesson.course_id != course_id:
        raise HTTPException(404, "Leçon introuvable")
    _can_manage(_course_or_404(db, course_id), user, db)
    if payload.expected_version != lesson.version:
        raise HTTPException(409, "Cette leçon a été modifiée depuis son ouverture. Recharge-la pour éviter d'écraser le travail d'un collègue.")
    if payload.title is not None: lesson.title = payload.title
    if payload.objectives is not None: lesson.objectives = payload.objectives
    if payload.content is not None: lesson.content = payload.content
    lesson.version += 1
    lesson.status = "draft"  # any edit requires review again
    db.add(AuditLog(actor_id=user.id, action="lesson.updated", entity_type="lesson", entity_id=lesson.id, details={"version": lesson.version}))
    db.commit()
    return {"id": lesson.id, "version": lesson.version, "status": lesson.status}


@router.post("/{course_id}/lessons/{lesson_id}/publish")
def publish_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    lesson = db.get(Lesson, lesson_id)
    if not lesson or lesson.course_id != course_id:
        raise HTTPException(404, "Leçon introuvable")
    _can_manage(_course_or_404(db, course_id), user, db, action="review")
    lesson.status = "published"
    lesson.reviewed_by = user.id
    db.add(AuditLog(actor_id=user.id, action="lesson.published", entity_type="lesson", entity_id=lesson.id, details={"version": lesson.version}))
    db.commit()
    return {"id": lesson.id, "status": lesson.status, "reviewed_by": lesson.reviewed_by}


@router.get("/{course_id}/members")
def list_members(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = _course_or_404(db, course_id)
    _can_manage(course, user, db, action="review")
    members = db.query(CourseMember, User).join(User, User.id == CourseMember.user_id).filter(CourseMember.course_id == course_id).all()
    return [{"id": member.id, "user_id": person.id, "email": person.email, "full_name": person.full_name, "role": member.role} for member, person in members]


@router.post("/{course_id}/members", status_code=201)
def add_member(course_id: str, payload: CourseMemberCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = _course_or_404(db, course_id)
    if user.role != "admin" and course.created_by != user.id:
        raise HTTPException(403, "Seul le créateur du cours ou l'administrateur peut gérer l'équipe.")
    member = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not member:
        raise HTTPException(404, "Aucun compte ne correspond à cette adresse e-mail. L'utilisateur doit d'abord créer son compte.")
    if member.role != "teacher":
        raise HTTPException(422, "Seuls les comptes enseignants peuvent être ajoutés comme responsables du cours.")
    existing = db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.user_id == member.id).first()
    if existing:
        existing.role = payload.role
        record = existing
    else:
        record = CourseMember(course_id=course_id, user_id=member.id, role=payload.role, added_by=user.id)
        db.add(record)
    db.add(AuditLog(actor_id=user.id, action="course.member_added", entity_type="course", entity_id=course_id, details={"member_email": member.email, "role": payload.role}))
    db.commit()
    return {"user_id": member.id, "email": member.email, "role": record.role}


@router.delete("/{course_id}/members/{member_id}")
def remove_member(course_id: str, member_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "teacher"))):
    course = _course_or_404(db, course_id)
    if user.role != "admin" and course.created_by != user.id:
        raise HTTPException(403, "Seul le créateur du cours ou l'administrateur peut gérer l'équipe.")
    record = db.query(CourseMember).filter(CourseMember.course_id == course_id, CourseMember.id == member_id).first()
    if not record:
        raise HTTPException(404, "Responsable du cours introuvable")
    db.delete(record)
    db.add(AuditLog(actor_id=user.id, action="course.member_removed", entity_type="course", entity_id=course_id, details={"membership_id": member_id}))
    db.commit()
    return {"removed": True}
