"""Durable PDF ingestion worker. Run with: python -m app.workers.document_worker"""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import AuditLog, CourseDocument, DocumentChunk, DocumentIngestionJob
from ..services.pdf_ingestion import extract_pdf_pages, make_chunks
from ..services.ollama_client import OllamaClient, OllamaUnavailable

logger = logging.getLogger("socra.document_worker")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
STALE_JOB_MINUTES = 30


def _extract_and_embed(data: bytes) -> tuple[list, list[dict], list[list[float]] | None]:
    pages = extract_pdf_pages(data)
    chunks = make_chunks(pages)
    if not chunks:
        raise ValueError("Aucun passage exploitable n'a été extrait du PDF.")
    vectors: list[list[float]] = []
    try:
        client = OllamaClient()
        for start in range(0, len(chunks), settings.embedding_batch_size):
            batch = [item["content"] for item in chunks[start:start + settings.embedding_batch_size]]
            batch_vectors = client.embed(batch)
            if len(batch_vectors) != len(batch):
                raise OllamaUnavailable("Ollama a renvoyé un nombre d'embeddings incorrect.")
            if any(
                len(vector) != settings.embedding_dimensions
                or any(not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in vector)
                for vector in batch_vectors
            ):
                raise OllamaUnavailable(
                    f"Embedding invalide : {settings.embedding_dimensions} valeurs numériques finies attendues."
                )
            vectors.extend(batch_vectors)
    except OllamaUnavailable:
        # Preserve extracted text when the embedding model is stopped or not
        # installed. The document remains usable for lexical RAG and can be
        # reindexed later when Ollama is ready.
        return pages, chunks, None
    return pages, chunks, vectors or None



def _persist_chunks(db: Session, document: CourseDocument, chunks: list[dict], vectors: list[list[float]] | None) -> None:
    for index, item in enumerate(chunks):
        db.add(DocumentChunk(
            course_id=document.course_id,
            document_id=document.id,
            page_number=item["page_number"],
            chunk_index=item["chunk_index"],
            content=item["content"],
            topic="Général",
            embedding=vectors[index] if vectors and index < len(vectors) else None,
        ))
    document.chunk_count = len(chunks)
    document.status = "indexed" if vectors and len(vectors) == len(chunks) else "text_extracted_no_embeddings"


def _safe_document_path(raw_path: str) -> Path:
    root = Path(settings.upload_dir).resolve()
    path = Path(raw_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Le chemin du document sort du répertoire de stockage autorisé.")
    return path


def _recover_stale_jobs(db: Session) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=STALE_JOB_MINUTES)
    stale = db.query(DocumentIngestionJob).filter(
        DocumentIngestionJob.status == "running",
        DocumentIngestionJob.started_at < cutoff,
    ).all()
    for job in stale:
        document = db.get(CourseDocument, job.document_id)
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.finished_at = datetime.now(timezone.utc)
            job.error = "Worker interrompu pendant le traitement ; nombre maximal de tentatives atteint."
            if document:
                document.status = "failed"
        else:
            job.status = "pending"
            job.started_at = None
            if document:
                document.status = "queued"
    if stale:
        db.commit()


def _claim_next_job(db: Session) -> str | None:
    _recover_stale_jobs(db)
    statement = (
        select(DocumentIngestionJob)
        .where(DocumentIngestionJob.status == "pending")
        .order_by(DocumentIngestionJob.created_at.asc())
        .limit(1)
    )
    if db.get_bind().dialect.name == "postgresql":
        statement = statement.with_for_update(skip_locked=True)
    job = db.execute(statement).scalar_one_or_none()
    if not job:
        db.rollback()
        return None
    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    job.attempts += 1
    document = db.get(CourseDocument, job.document_id)
    if document:
        document.status = "processing"
    job.error = ""
    job_id = job.id
    db.commit()
    return job_id


def _persist_ingestion(db: Session, job: DocumentIngestionJob, document: CourseDocument) -> None:
    path = _safe_document_path(document.storage_path)
    if not path.is_file():
        raise FileNotFoundError("Le fichier PDF n'existe plus dans le stockage.")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    size = path.stat().st_size
    if size <= 0 or size > max_bytes:
        raise ValueError("Le PDF stocké est vide ou dépasse la taille maximale autorisée.")
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise ValueError("Le contenu stocké n'est plus un PDF valide.")

    pages, chunks, vectors = _extract_and_embed(data)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == document.id).delete(synchronize_session=False)
    document.page_count = len(pages)
    document.version += 1 if job.action == "reindex" else 0
    _persist_chunks(db, document, chunks, vectors)
    job.status = "completed"
    job.error = ""
    job.finished_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        actor_id=document.uploaded_by,
        action="document.indexed" if document.status == "indexed" else "document.text_extracted",
        entity_type="document",
        entity_id=document.id,
        details={"job_id": job.id, "pages": len(pages), "chunks": len(chunks), "embedding_count": len(vectors or [])},
    ))
    db.commit()


def process_job(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(DocumentIngestionJob, job_id)
        if not job or job.status != "running":
            return
        document = db.get(CourseDocument, job.document_id)
        if not document:
            job.status = "failed"
            job.error = "Document associé introuvable."
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return
        try:
            _persist_ingestion(db, job, document)
            logger.info("PDF traité : document=%s job=%s status=%s", document.id, job.id, document.status)
        except Exception as exc:  # keep the durable job state even for unexpected parser/DB errors
            db.rollback()
            job = db.get(DocumentIngestionJob, job_id)
            document = db.get(CourseDocument, job.document_id) if job else None
            if not job:
                logger.exception("Job disparu pendant son traitement : %s", job_id)
                return
            job.error = f"{type(exc).__name__}: {exc}"[:2000]
            job.finished_at = None
            permanent_error = isinstance(exc, (ValueError, FileNotFoundError))
            if not permanent_error and job.attempts < job.max_attempts:
                job.status = "pending"
                if document:
                    document.status = "queued"
                logger.warning("Échec temporaire du job %s (tentative %s/%s): %s", job.id, job.attempts, job.max_attempts, exc)
            else:
                job.status = "failed"
                job.finished_at = datetime.now(timezone.utc)
                if document:
                    document.status = "failed"
                logger.exception("Échec définitif du job %s", job.id)
            db.commit()


def run_once() -> bool:
    with SessionLocal() as db:
        job_id = _claim_next_job(db)
    if not job_id:
        return False
    process_job(job_id)
    return True


def main() -> None:
    logger.info("Worker d'ingestion SOCRA démarré (poll=%ss)", settings.document_job_poll_seconds)
    while True:
        try:
            if not run_once():
                time.sleep(max(0.5, settings.document_job_poll_seconds))
        except KeyboardInterrupt:
            logger.info("Arrêt demandé")
            break
        except Exception:
            logger.exception("Erreur dans la boucle du worker")
            time.sleep(max(1.0, settings.document_job_poll_seconds))


if __name__ == "__main__":
    main()
