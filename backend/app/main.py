from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, init_db
from .models import User, Meeting
from .security import hash_password
from .routers import auth, courses, documents, tutor, quizzes, meetings, integrations, notes, flashcards, chat, ai
from .services.ollama_client import OllamaClient
from .services.ai_engine import get_ai_engine
from .services.secret_storage import encrypt_secret
from .services.pdf_ingestion import get_ocr_status

@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment.lower() in {"production", "prod"}:
        if len(settings.jwt_secret_key) < 32 or "unsafe-test" in settings.jwt_secret_key or "CHANGE_ME" in settings.jwt_secret_key:
            raise RuntimeError("En production, JWT_SECRET_KEY doit être une clé aléatoire d'au moins 32 caractères.")
        if not settings.bootstrap_admin_password or len(settings.bootstrap_admin_password) < 12 or "CHANGE_ME" in settings.bootstrap_admin_password:
            raise RuntimeError("En production, BOOTSTRAP_ADMIN_PASSWORD doit être défini avec au moins 12 caractères.")
        if len(settings.bbb_encryption_key) < 32 or "CHANGE_ME" in settings.bbb_encryption_key:
            raise RuntimeError("En production, définis BBB_ENCRYPTION_KEY avec au moins 32 caractères aléatoires pour protéger les secrets de réunion.")

    # Refuser dès le démarrage toute configuration non locale dans cette livraison.
    get_ai_engine()
    init_db()
    with SessionLocal() as db:
        # Create the bootstrap administrator when configured. This is separate
        # from secret migration so older meeting credentials are always
        # encrypted even when bootstrap account creation is disabled.
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
            email = settings.bootstrap_admin_email.strip().lower()
            existing = db.query(User).filter(User.email == email).first()
            if not existing:
                db.add(User(email=email, full_name=settings.bootstrap_admin_name, role="admin", password_hash=hash_password(settings.bootstrap_admin_password)))
                db.commit()

        # Re-encrypt passcodes created by earlier MVP builds. Existing
        # ciphertext is left untouched; no passcode is exposed in responses.
        legacy_changed = False
        for meeting in db.query(Meeting).all():
            if not meeting.attendee_password.startswith("enc:v1:"):
                meeting.attendee_password = encrypt_secret(meeting.attendee_password)
                legacy_changed = True
            if not meeting.moderator_password.startswith("enc:v1:"):
                meeting.moderator_password = encrypt_secret(meeting.moderator_password)
                legacy_changed = True
        if legacy_changed:
            db.commit()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Plateforme locale SOCRA : cours PDF, RAG, tutorat socratique, quiz adaptatifs et salles BigBlueButton.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request, call_next):
    # SameSite=Strict is the primary CSRF mitigation for browser sessions.
    # Also reject an explicit cross-origin state-changing request when the
    # browser supplied an Origin header. Bearer-only API clients are unaffected.
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.cookies.get("socra_access_token"):
        origin = request.headers.get("origin")
        if origin:
            origin_host = urlparse(origin).netloc.lower()
            request_host = request.headers.get("host", "").lower()
            if origin_host and request_host and origin_host != request_host:
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=403, content={"detail": "Origine de requête non autorisée."})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    if request.url.path not in {"/docs", "/redoc"}:
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    return response

app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(courses.router, prefix=settings.api_prefix)
app.include_router(documents.router, prefix=settings.api_prefix)
app.include_router(tutor.router, prefix=settings.api_prefix)
app.include_router(quizzes.router, prefix=settings.api_prefix)
app.include_router(meetings.router, prefix=settings.api_prefix)
app.include_router(integrations.router, prefix=settings.api_prefix)
app.include_router(notes.router, prefix=settings.api_prefix)
app.include_router(flashcards.router, prefix=settings.api_prefix)
app.include_router(chat.router, prefix=settings.api_prefix)
app.include_router(ai.router, prefix=settings.api_prefix)


@app.get("/")
def root():
    return {"name": settings.app_name, "docs": "/docs", "api": settings.api_prefix}


@app.get("/health")
def health():
    from .db import engine
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
            pgvector_ok = False
            if engine.dialect.name == "postgresql":
                pgvector_ok = bool(connection.exec_driver_sql("SELECT 1 FROM pg_extension WHERE extname = 'vector'").first())
        if engine.dialect.name != "postgresql":
            pgvector_ok = False
        db_ok = True
    except Exception:
        db_ok = False
        pgvector_ok = False
    ocr = get_ocr_status()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "pgvector": pgvector_ok,
        "ollama": OllamaClient().health(),
        "ai_mode": settings.ai_mode,
        "ai_provider": settings.ai_provider,
        "ai_cloud_fallback": settings.ai_cloud_fallback,
        "ocr": ocr["available"],
        "ocr_languages": ocr["languages"],
        "ocr_required_languages": ocr["required_languages"],
        "bbb_configured": bool(settings.bbb_base_url and settings.bbb_shared_secret),
    }
