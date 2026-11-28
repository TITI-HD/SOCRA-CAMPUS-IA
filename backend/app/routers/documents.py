import hashlib
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..db import get_db
from ..models import AuditLog, Course, CourseDocument, CourseMember, DocumentIngestionJob, User
from ..security import get_current_user, require_roles

router = APIRouter(prefix="/courses", tags=["Documents et ingestion PDF"])
_UPLOAD_READ_SIZE = 1024 * 1024


def _authorized_course(db: Session, course_id: str, user: User) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    if user.role != "admin" and course.created_by != user.id:
        member = db.query(CourseMember).filter(
            CourseMember.course_id == course_id,
            CourseMember.user_id == user.id,
            CourseMember.role == "editor",
        ).first()
        if not member:
            raise HTTPException(403, "Seul un responsable éditeur du cours ou un administrateur peut gérer les documents.")
    return course


def _bounded_store_upload(file: UploadFile, folder: Path) -> tuple[Path, str, int]:
    """Write the incoming stream in bounded chunks; never buffer the full upload."""
    max_bytes = settings.max_upload_mb * 1024 * 1024
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    total = 0
    first_bytes = bytearray()
    descriptor, temp_name = tempfile.mkstemp(prefix=".upload-", suffix=".tmp", dir=folder)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as destination:
            while True:
                chunk = file.file.read(_UPLOAD_READ_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(413, f"Taille maximale : {settings.max_upload_mb} Mo.")
                if len(first_bytes) < 1024:
                    first_bytes.extend(chunk[:1024 - len(first_bytes)])
                if total == len(chunk) and b"%PDF-" not in first_bytes:
                    raise HTTPException(415, "Le fichier ne semble pas être un PDF valide.")
                digest.update(chunk)
                destination.write(chunk)
        if total == 0:
            raise HTTPException(400, "Le fichier envoyé est vide.")
        if b"%PDF-" not in first_bytes:
            raise HTTPException(415, "Le fichier ne semble pas être un PDF valide.")
        return temp_path, digest.hexdigest(), total
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def _latest_job(db: Session, document_id: str) -> DocumentIngestionJob | None:
    return (
        db.query(DocumentIngestionJob)
        .filter(DocumentIngestionJob.document_id == document_id)
        .order_by(DocumentIngestionJob.created_at.desc())
        .first()
    )


@router.post("/{course_id}/documents", status_code=status.HTTP_202_ACCEPTED)
def upload_document(
    course_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "teacher")),
):
    """Store a PDF and enqueue durable ingestion; the API never waits for Ollama."""
    course = _authorized_course(db, course_id, user)
    filename = Path(file.filename or "document.pdf").name.replace("\x00", "").strip()[:255]
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Seuls les PDF sont acceptés.")

    folder = Path(settings.upload_dir).resolve() / course_id
    temp_path, digest, size_bytes = _bounded_store_upload(file, folder)
    safe_path = folder / f"{digest}.pdf"
    try:
        existing = db.query(CourseDocument).filter(
            CourseDocument.course_id == course_id,
            CourseDocument.sha256 == digest,
        ).first()
        if existing:
            raise HTTPException(409, "Ce PDF est déjà présent dans ce cours.")

        os.replace(temp_path, safe_path)
        document = CourseDocument(
            course_id=course_id,
            filename=filename or "document.pdf",
            storage_path=str(safe_path),
            sha256=digest,
            status="queued",
            uploaded_by=user.id,
        )
        db.add(document)
        db.flush()
        job = DocumentIngestionJob(
            document_id=document.id,
            action="ingest",
            status="pending",
            max_attempts=max(1, settings.document_job_max_attempts),
        )
        db.add(job)
        db.add(AuditLog(
            actor_id=user.id,
            action="document.upload_queued",
            entity_type="document",
            entity_id=document.id,
            details={"filename": filename, "sha256": digest, "size_bytes": size_bytes, "job_id": job.id},
        ))
        course.version += 1
        db.commit()
        return {
            "id": document.id,
            "filename": document.filename,
            "status": document.status,
            "job_id": job.id,
            "job_status": job.status,
            "size_bytes": size_bytes,
            "status_url": f"/api/v1/courses/{course_id}/documents/{document.id}/status",
            "note": "Le PDF est enregistré. Son extraction et son indexation se font en arrière-plan.",
        }
    except HTTPException:
        db.rollback()
        if safe_path.exists() and not db.query(CourseDocument).filter(CourseDocument.sha256 == digest).first():
            safe_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        db.rollback()
        if safe_path.exists() and not db.query(CourseDocument).filter(CourseDocument.sha256 == digest).first():
            safe_path.unlink(missing_ok=True)
        raise HTTPException(500, f"Impossible d'enregistrer le PDF : {exc}") from exc
    finally:
        temp_path.unlink(missing_ok=True)


@router.post("/{course_id}/documents/{document_id}/reindex", status_code=status.HTTP_202_ACCEPTED)
def reindex_document(
    course_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "teacher")),
):
    _authorized_course(db, course_id, user)
    document = db.get(CourseDocument, document_id)
    if not document or document.course_id != course_id:
        raise HTTPException(404, "Document introuvable")
    latest = _latest_job(db, document_id)
    if latest and latest.status in {"pending", "running"}:
        raise HTTPException(409, "Une opération est déjà en cours pour ce document.")
    job = DocumentIngestionJob(
        document_id=document.id,
        action="reindex",
        status="pending",
        max_attempts=max(1, settings.document_job_max_attempts),
    )
    document.status = "queued"
    db.add(job)
    db.add(AuditLog(
        actor_id=user.id,
        action="document.reindex_queued",
        entity_type="document",
        entity_id=document.id,
        details={"job_id": job.id, "document_version": document.version},
    ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Une opération est déjà en cours pour ce document.") from exc
    return {"id": document.id, "status": document.status, "job_id": job.id, "job_status": job.status}


@router.get("/{course_id}/documents/{document_id}/status")
def document_status(
    course_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _authorized_course(db, course_id, user)
    document = db.get(CourseDocument, document_id)
    if not document or document.course_id != course_id:
        raise HTTPException(404, "Document introuvable")
    job = _latest_job(db, document_id)
    return {
        "id": document.id,
        "filename": document.filename,
        "status": document.status,
        "page_count": document.page_count,
        "chunk_count": document.chunk_count,
        "version": document.version,
        "job": None if not job else {
            "id": job.id,
            "action": job.action,
            "status": job.status,
            "attempts": job.attempts,
            "max_attempts": job.max_attempts,
            "error": job.error or None,
            "created_at": job.created_at.isoformat(),
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        },
    }
