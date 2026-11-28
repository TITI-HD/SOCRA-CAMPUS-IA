from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
import httpx

from ..config import settings
from ..db import get_db, engine
from ..models import Course, CourseDocument, User
from ..security import get_current_user
from ..services.ollama_client import OllamaClient
from ..services.ai_engine import get_ai_engine
from ..services.pdf_ingestion import get_ocr_status

router = APIRouter(prefix="/integrations", tags=["Intégrations"])


@router.get("/status")
def integration_status(user: User = Depends(get_current_user)):
    openmaic_available = False
    try:
        response = httpx.get(settings.openmaic_url.rstrip("/"), timeout=2.0, follow_redirects=True)
        openmaic_available = response.is_success
    except httpx.HTTPError:
        pass
    pgvector_available = False
    if engine.dialect.name == "postgresql":
        try:
            with engine.connect() as connection:
                pgvector_available = bool(connection.exec_driver_sql("SELECT 1 FROM pg_extension WHERE extname = 'vector'").first())
        except Exception:
            pgvector_available = False
    ocr = get_ocr_status()
    return {
        "openmaic_url": settings.openmaic_url,
        "openmaic_available": openmaic_available,
        "pgvector_available": pgvector_available,
        "ollama_available": OllamaClient().health(),
        "ai_engine": get_ai_engine().status(),
        "ocr_available": ocr["available"],
        "tesseract_available": ocr["tesseract_available"],
        "ocr_languages": ocr["languages"],
        "ocr_required_languages": ocr["required_languages"],
        "bigbluebutton_configured": bool(settings.bbb_base_url and settings.bbb_shared_secret),
        "notes": {
            "openmaic": "Moteur de classe multi-agents ; le bouton d'ouverture s'appuie sur OPENMAIC_URL.",
            "bigbluebutton": "L'API BBB est appelée côté serveur ; le secret ne doit jamais être transmis au navigateur.",
            "ocr": "L'OCR des pages scannées nécessite pypdfium2, pytesseract et Tesseract avec les langues fra+eng.",
        },
    }


@router.get("/courses/{course_id}/openmaic-prompt", response_class=PlainTextResponse)
def openmaic_prompt(course_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Cours introuvable")
    docs = db.query(CourseDocument).filter(CourseDocument.course_id == course_id).all()
    doc_names = "\n".join(f"- {d.filename} ({d.page_count} pages, état : {d.status})" for d in docs) or "- Aucun PDF importé"
    persona_path = Path(__file__).resolve().parents[1] / "prompts" / "socra_persona.md"
    persona = persona_path.read_text(encoding="utf-8") if persona_path.exists() else "Adopte la méthode socratique SOCRA."
    prompt = f"""# Brief OpenMAIC — SOCRA

Génère une classe pédagogique en français pour le cours **{course.title}**.

Matière : {course.subject}
Description : {course.description}
Documents à joindre manuellement dans OpenMAIC :
{doc_names}

Règles : les documents PDF joints sont les sources de vérité. Cite les pages dans les explications, indique toute information absente comme « non établie par la source », crée des leçons structurées, activités, quiz, discussions et supports multimédias quand un fournisseur compatible est configuré. Ne révèle aucun corrigé avant la remise de l'apprenant.

## Persona SOCRA à appliquer
{persona}

## Contrainte locale
Privilégie les modèles locaux configurés dans OpenMAIC. La génération initiale doit être terminée avant de travailler hors connexion ; les médias distants non téléchargés ne seront pas disponibles offline.
"""
    return prompt
