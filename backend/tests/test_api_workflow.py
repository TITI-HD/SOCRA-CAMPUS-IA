"""End-to-end API workflow tests with a temporary SQLite DB and a deterministic fake LLM."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import db as db_module
from app import main as main_module
from app.db import Base
from app.config import settings
from app.services.ollama_client import OllamaClient
import app.services.rag as rag_module


class FakeLLM:
    chat_prompts = []

    def embed(self, texts):
        # Deterministic 768-dimension vectors; real Ollama embeddings are tested at deployment.
        return [[1.0 if i == 0 else 0.0 for i in range(768)] for _ in texts]

    def chat(self, messages, json_mode=False, temperature=0.2):
        joined = "\n".join(item.get("content", "") for item in messages)
        FakeLLM.chat_prompts.append(joined)
        if json_mode and "cartes mémoire" in joined.lower():
            import json
            return json.dumps({
                "title": "Cartes de démonstration",
                "cards": [
                    {"front": f"Question mémoire {i + 1} ?", "back": f"Réponse documentée {i + 1}.",
                     "topic": "Préparation Ansible", "source_reference": "Document, page 1"}
                    for i in range(3)
                ],
            })
        if json_mode and "Génère" in joined:
            import json
            return json.dumps({
                "title": "Quiz pilote généré",
                "questions": [
                    {"prompt": "", "choices": ["Invalide", "Question", "Test"], "correct_index": 0},
                ] + [
                    {"prompt": f"Question de test {i + 1} ?", "choices": ["Oui", "Non", "À vérifier"],
                     "correct_index": 0, "explanation": "La source pilote le précise.",
                     "topic": "Préparation Ansible", "source_reference": "Document, page 1"}
                    for i in range(3)
                ],
            })
        if json_mode:
            import json
            return json.dumps({
                "title": "Leçon / fiche de remédiation", "objectives": ["Identifier les prérequis"],
                "sections": [{"title": "Prérequis", "body": "La VM doit avoir un client WireGuard actif."}],
                "recap": "Vérifier la cible avant de poursuivre.",
                "source_notes": "Document, page 1", "questions_de_reflexion": ["Quel test faut-il lancer ?"],
                "sources": ["Document, page 1"],
            })
        return "Je vais t'aider à raisonner. Quel prérequis réseau as-tu déjà vérifié ?"

    def health(self):
        return True


def _pdf_bytes() -> bytes:
    stream = BytesIO()
    doc = canvas.Canvas(stream)
    doc.drawString(72, 720, "La VM cible doit posseder un client WireGuard actif.")
    doc.drawString(72, 700, "Tester ensuite la connexion avec Ansible ping.")
    doc.save()
    return stream.getvalue()


@pytest.fixture()
def client(monkeypatch, tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(db_module, "SessionLocal", Session)
    monkeypatch.setattr(main_module, "SessionLocal", Session)
    monkeypatch.setattr(main_module, "init_db", lambda: Base.metadata.create_all(bind=engine))
    monkeypatch.setattr(rag_module, "engine", engine)
    monkeypatch.setattr(OllamaClient, "embed", FakeLLM.embed)
    monkeypatch.setattr(OllamaClient, "chat", FakeLLM.chat)
    monkeypatch.setattr(OllamaClient, "health", FakeLLM.health)
    monkeypatch.setattr(settings, "bootstrap_admin_email", "admin@socra.test")
    monkeypatch.setattr(settings, "bootstrap_admin_password", "Admin-Pass-12345")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "jwt_secret_key", "integration-test-secret-at-least-32-bytes")
    monkeypatch.setattr(settings, "return_bearer_token", True)
    monkeypatch.setattr(settings, "class_adaptation_min_learners", 3)

    with TestClient(main_module.app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _token(client, email, password):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_course_pdf_rag_lesson_socratic_quiz_and_private_notes(client, monkeypatch):
    admin_token = _token(client, "admin@socra.test", "Admin-Pass-12345")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["database"] is True
    integration_status = client.get("/api/v1/integrations/status", headers=admin_headers)
    assert integration_status.status_code == 200
    assert isinstance(integration_status.json()["ocr_available"], bool)

    # The admin screen is backed by authenticated summary and audit endpoints.
    summary = client.get("/api/v1/auth/admin/summary", headers=admin_headers)
    assert summary.status_code == 200
    assert summary.json()["users_total"] >= 1
    self_demote = client.patch(f"/api/v1/auth/admin/users/{client.get('/api/v1/auth/me', headers=admin_headers).json()['id']}/role", headers=admin_headers, json={"role": "teacher"})
    assert self_demote.status_code == 409
    self_deactivate = client.patch(f"/api/v1/auth/admin/users/{client.get('/api/v1/auth/me', headers=admin_headers).json()['id']}/active", headers=admin_headers, json={"active": False})
    assert self_deactivate.status_code == 409

    # Promote an instructor, then create a course.
    student = client.post("/api/v1/auth/register", json={
        "email": "teacher@socra.test", "full_name": "Enseignant Démo", "password": "Teacher-Pass-123",
    })
    assert student.status_code == 201
    role = client.patch(f"/api/v1/auth/admin/users/{student.json()['id']}/role", headers=admin_headers, json={"role": "teacher"})
    assert role.status_code == 200
    summary = client.get("/api/v1/auth/admin/summary", headers=admin_headers)
    assert summary.status_code == 200 and summary.json()["roles"]["teacher"] == 1
    logs = client.get("/api/v1/auth/admin/audit-logs?limit=20", headers=admin_headers)
    assert logs.status_code == 200 and any(item["action"] == "user.role_changed" for item in logs.json())
    teacher_token = _token(client, "teacher@socra.test", "Teacher-Pass-123")
    teacher_headers = {"Authorization": f"Bearer {teacher_token}"}

    course = client.post("/api/v1/courses", headers=teacher_headers, json={
        "title": "Cours de démonstration", "description": "Cours API", "subject": "DevOps",
    })
    assert course.status_code == 201, course.text
    course_id = course.json()["id"]

    teammate = client.post("/api/v1/auth/register", json={
        "email": "reviewer@socra.test", "full_name": "Relecteur Démo", "password": "Reviewer-Pass-123",
    })
    assert teammate.status_code == 201
    promoted = client.patch(f"/api/v1/auth/admin/users/{teammate.json()['id']}/role", headers=admin_headers, json={"role": "teacher"})
    assert promoted.status_code == 200
    added_member = client.post(f"/api/v1/courses/{course_id}/members", headers=teacher_headers, json={"email": "reviewer@socra.test", "role": "reviewer"})
    assert added_member.status_code == 201
    team = client.get(f"/api/v1/courses/{course_id}/members", headers=teacher_headers)
    assert team.status_code == 200 and len(team.json()) == 1
    removed_member = client.delete(f"/api/v1/courses/{course_id}/members/{team.json()[0]['id']}", headers=teacher_headers)
    assert removed_member.status_code == 200

    # Ingest a real text PDF with deterministic test embeddings.
    upload = client.post(
        f"/api/v1/courses/{course_id}/documents", headers=teacher_headers,
        files={"file": ("prerequis.pdf", b"not a pdf", "application/pdf")},
    )
    assert upload.status_code == 415

    original_limit = settings.max_upload_mb
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    oversized = client.post(
        f"/api/v1/courses/{course_id}/documents", headers=teacher_headers,
        files={"file": ("prerequis.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert oversized.status_code == 413
    monkeypatch.setattr(settings, "max_upload_mb", original_limit)

    upload = client.post(
        f"/api/v1/courses/{course_id}/documents", headers=teacher_headers,
        files={"file": ("prerequis.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert upload.status_code == 202, upload.text
    assert upload.json()["status"] == "queued"
    from app.workers.document_worker import run_once
    assert run_once() is True
    document_status = client.get(upload.json()["status_url"], headers=teacher_headers)
    assert document_status.status_code == 200
    assert document_status.json()["status"] == "indexed"
    assert document_status.json()["chunk_count"] >= 1
    assert document_status.json()["job"]["status"] == "completed"

    # Generate a source-grounded lesson; it remains a draft until publication.
    lesson = client.post(f"/api/v1/courses/{course_id}/lessons/generate", headers=teacher_headers, json={"instruction": "Présente les prérequis"})
    assert lesson.status_code == 201, lesson.text
    lesson_id = lesson.json()["id"]
    assert lesson.json()["status"] == "draft"

    learner = client.post("/api/v1/auth/register", json={
        "email": "learner@socra.test", "full_name": "Apprenant Démo", "password": "Learner-Pass-123",
    })
    assert learner.status_code == 201
    learner_token = _token(client, "learner@socra.test", "Learner-Pass-123")
    learner_headers = {"Authorization": f"Bearer {learner_token}"}
    hidden_draft = client.get(f"/api/v1/courses/{course_id}/lessons/{lesson_id}", headers=learner_headers)
    assert hidden_draft.status_code == 404
    publish = client.post(f"/api/v1/courses/{course_id}/lessons/{lesson_id}/publish", headers=teacher_headers)
    assert publish.status_code == 200
    visible_lesson = client.get(f"/api/v1/courses/{course_id}/lessons/{lesson_id}", headers=learner_headers)
    assert visible_lesson.status_code == 200

    note = client.post(f"/api/v1/courses/{course_id}/notes", headers=learner_headers, json={
        "title": "Mon rappel", "content": "Je dois vérifier WireGuard avant le ping Ansible.",
    })
    assert note.status_code == 201

    tutor = client.post("/api/v1/tutor/chat", headers=learner_headers, json={
        "course_id": course_id, "message": "Pourquoi faut-il WireGuard ?",
    })
    assert tutor.status_code == 200, tutor.text
    assert "?" in tutor.json()["reply"]

    guide = client.post(f"/api/v1/tutor/study-guide/{course_id}", headers=learner_headers)
    assert guide.status_code == 200, guide.text
    assert guide.json()["based_on_notes"] == 1

    generated_quiz = client.post(f"/api/v1/courses/{course_id}/quizzes/generate", headers=teacher_headers, json={"count": 3, "difficulty": "easy"})
    assert generated_quiz.status_code == 201, generated_quiz.text
    quiz_id = generated_quiz.json()["id"]
    quiz_view = client.get(f"/api/v1/quizzes/{quiz_id}", headers=learner_headers)
    assert quiz_view.status_code == 200
    assert len(quiz_view.json()["questions"]) == 3
    assert all("correct_index" not in q and "explanation" not in q for q in quiz_view.json()["questions"])

    answers = [{"question_id": q["id"], "selected_index": 0} for q in quiz_view.json()["questions"]]
    submitted = client.post(f"/api/v1/quizzes/{quiz_id}/submit", headers=learner_headers, json={"answers": answers})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["score"] == 3
    assert submitted.json()["passed"] is True
    assert len(submitted.json()["corrections"]) == 3

    class_progress = client.get(f"/api/v1/courses/{course_id}/progress/class", headers=teacher_headers)
    assert class_progress.status_code == 200, class_progress.text
    assert class_progress.json()["learners_with_attempts"] == 1
    assert class_progress.json()["attempts_count"] == 1
    assert class_progress.json()["average_score_percent"] == 100.0
    assert class_progress.json()["weak_topics"] == []
    assert class_progress.json()["insufficient_sample_topics"] == ["Préparation Ansible"]

    # Generate and review flashcards. The schedule is stored per learner.
    generated_cards = client.post(f"/api/v1/courses/{course_id}/flashcards/generate", headers=teacher_headers, json={"count": 3})
    assert generated_cards.status_code == 201, generated_cards.text
    due_cards = client.get(f"/api/v1/courses/{course_id}/flashcards/due", headers=learner_headers)
    assert due_cards.status_code == 200 and len(due_cards.json()) == 3
    reviewed = client.post(f"/api/v1/flashcards/{due_cards.json()[0]['id']}/review", headers=learner_headers, json={"quality": 5})
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["repetitions"] == 1
    assert reviewed.json()["interval_days"] == 1

    # A weak class topic must be derived from students, never from the teacher's own history.
    wrong_answers = [{"question_id": q["id"], "selected_index": 1} for q in quiz_view.json()["questions"]]
    wrong_submit = client.post(f"/api/v1/quizzes/{quiz_id}/submit", headers=learner_headers, json={"answers": wrong_answers})
    assert wrong_submit.status_code == 200
    # Two additional learners confirm that the weak topic is a cohort trend.
    for email, full_name in (("learner-two@socra.test", "Apprenant deux"), ("learner-three@socra.test", "Apprenant trois")):
        account = client.post("/api/v1/auth/register", json={
            "email": email, "full_name": full_name, "password": "Learner-Pass-123",
        })
        assert account.status_code == 201
        token = _token(client, email, "Learner-Pass-123")
        result = client.post(f"/api/v1/quizzes/{quiz_id}/submit", headers={"Authorization": f"Bearer {token}"}, json={"answers": wrong_answers})
        assert result.status_code == 200
    class_progress = client.get(f"/api/v1/courses/{course_id}/progress/class", headers=teacher_headers)
    assert class_progress.json()["learners_with_attempts"] == 3
    assert class_progress.json()["attempts_count"] == 4
    assert class_progress.json()["latest_attempts_count"] == 3
    assert class_progress.json()["weak_topics"] == ["Préparation Ansible"]
    FakeLLM.chat_prompts.clear()
    adapted_quiz = client.post(f"/api/v1/courses/{course_id}/quizzes/generate", headers=teacher_headers, json={"count": 3, "difficulty": "easy"})
    assert adapted_quiz.status_code == 201, adapted_quiz.text
    assert adapted_quiz.json()["targeted_weak_topics"] == ["Préparation Ansible"]
    assert any("Préparation Ansible" in prompt for prompt in FakeLLM.chat_prompts)

    # Notes are private even when another learner is in the same course.
    second = client.post("/api/v1/auth/register", json={
        "email": "second@socra.test", "full_name": "Deuxième apprenant", "password": "Second-Pass-123",
    })
    assert second.status_code == 201
    second_token = _token(client, "second@socra.test", "Second-Pass-123")
    other_notes = client.get(f"/api/v1/courses/{course_id}/notes", headers={"Authorization": f"Bearer {second_token}"})
    assert other_notes.status_code == 200
    assert other_notes.json() == []

    progress = client.get(f"/api/v1/courses/{course_id}/progress", headers=learner_headers)
    assert progress.status_code == 200
    assert progress.json()["attempts"][0]["score"] == 3


def test_seed_contains_the_source_sigec_15_question_quiz(client, monkeypatch):
    from app import seed_demo as seed_module
    monkeypatch.setattr(seed_module, "SessionLocal", db_module.SessionLocal)
    monkeypatch.setattr(seed_module, "init_db", lambda: Base.metadata.create_all(bind=db_module.engine))
    seed_module.main()

    admin_token = _token(client, "admin@socra.test", "Admin-Pass-12345")
    headers = {"Authorization": f"Bearer {admin_token}"}
    courses = client.get("/api/v1/courses", headers=headers)
    sigec = next(item for item in courses.json() if item["title"] == "SIGEC — Déploiement automatisé")
    quizzes = client.get(f"/api/v1/courses/{sigec['id']}/quizzes", headers=headers)
    assert quizzes.status_code == 200
    assert len(quizzes.json()) == 1
    quiz = client.get(f"/api/v1/quizzes/{quizzes.json()[0]['id']}", headers=headers)
    assert quiz.status_code == 200
    assert quiz.json()["threshold"] == 80
    assert len(quiz.json()["questions"]) == 15
    assert all("correct_index" not in q and "explanation" not in q for q in quiz.json()["questions"])


def test_browser_session_uses_httponly_cookie_and_rejects_cross_origin_logout(client):
    login = client.post("/api/v1/auth/login", json={
        "email": "admin@socra.test", "password": "Admin-Pass-12345",
    })
    assert login.status_code == 200
    set_cookie = login.headers.get("set-cookie", "").lower()
    assert "socra_access_token=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    # The browser can use the cookie without exposing a bearer token to JS.
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    forbidden = client.post("/api/v1/auth/logout", headers={"Origin": "https://attacker.example"})
    assert forbidden.status_code == 403
    still_authenticated = client.get("/api/v1/auth/me")
    assert still_authenticated.status_code == 200

    logout = client.post("/api/v1/auth/logout", headers={"Origin": "http://testserver"})
    assert logout.status_code == 200
    after_logout = client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401


def test_study_chat_supports_general_and_multi_document_sessions(client):
    from app.db import SessionLocal
    from app.models import CourseDocument, DocumentChunk

    admin_token = _token(client, "admin@socra.test", "Admin-Pass-12345")
    headers = {"Authorization": f"Bearer {admin_token}"}
    course_response = client.post(
        "/api/v1/courses",
        headers=headers,
        json={"title": "Corpus multi-documents", "description": "Test de fusion", "subject": "Réseau"},
    )
    assert course_response.status_code == 201, course_response.text
    course_id = course_response.json()["id"]

    with SessionLocal() as db:
        first = CourseDocument(
            course_id=course_id, filename="wireguard.pdf", storage_path="/tmp/wireguard.pdf",
            sha256="1" * 64, uploaded_by=client.get("/api/v1/auth/me", headers=headers).json()["id"],
            status="indexed", chunk_count=1,
        )
        second = CourseDocument(
            course_id=course_id, filename="ansible.pdf", storage_path="/tmp/ansible.pdf",
            sha256="2" * 64, uploaded_by=first.uploaded_by, status="indexed", chunk_count=1,
        )
        db.add_all([first, second])
        db.flush()
        db.add_all([
            DocumentChunk(course_id=course_id, document_id=first.id, page_number=2, chunk_index=0,
                          topic="WireGuard", content="WireGuard utilise des clés publiques et privées pour établir un tunnel VPN.", embedding=None),
            DocumentChunk(course_id=course_id, document_id=second.id, page_number=4, chunk_index=0,
                          topic="Ansible", content="Ansible automatise les tâches de configuration des serveurs.", embedding=None),
        ])
        db.commit()
        first_id, second_id = first.id, second.id

    create = client.post("/api/v1/chat/sessions", headers=headers, json={
        "title": "Révision réseau", "course_id": course_id, "document_ids": [first_id],
    })
    assert create.status_code == 201, create.text
    session_id = create.json()["id"]
    sent = client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Explique le rôle des clés WireGuard."},
    )
    assert sent.status_code == 200, sent.text
    sources = sent.json()["assistant_message"]["sources"]
    assert sources and {item["document_id"] for item in sources} == {first_id}
    assert all(item["filename"] == "wireguard.pdf" for item in sources)
    history = client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=headers)
    assert history.status_code == 200
    assert [item["role"] for item in history.json()] == ["user", "assistant"]

    # Another account cannot inspect someone else's private conversation.
    learner = client.post("/api/v1/auth/register", json={
        "email": "private-chat@socra.test", "full_name": "Compte privé", "password": "Private-Chat-123",
    })
    assert learner.status_code == 201
    learner_token = _token(client, "private-chat@socra.test", "Private-Chat-123")
    foreign = client.get(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {learner_token}"},
    )
    assert foreign.status_code == 404

    # No course is a genuine general chat: it does not silently retrieve course data.
    general = client.post("/api/v1/chat/sessions", headers=headers, json={"title": "Discussion générale"})
    assert general.status_code == 201, general.text
    general_id = general.json()["id"]
    general_send = client.post(
        f"/api/v1/chat/sessions/{general_id}/messages", headers=headers,
        json={"content": "Donne-moi une méthode pour organiser mes révisions."},
    )
    assert general_send.status_code == 200, general_send.text
    assert general_send.json()["assistant_message"]["sources"] == []

    deleted = client.delete(f"/api/v1/chat/sessions/{general_id}", headers=headers)
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True


def test_login_upgrades_imported_campus_scrypt_hash_to_socra_hash(client):
    import base64
    import hashlib
    from app.db import SessionLocal
    from app.models import User

    password = "Ancien-Compte-Campus-123"
    salt = b"campus-user-salt"
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    encode = lambda value: base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
    campus_hash = f"scrypt$16384$8$1${encode(salt)}${encode(digest)}"
    with SessionLocal() as db:
        db.add(User(
            email="campus-import@socra.test",
            full_name="Compte Campus importé",
            role="student",
            password_hash=campus_hash,
        ))
        db.commit()

    response = client.post("/api/v1/auth/login", json={"email": "campus-import@socra.test", "password": password})
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        imported = db.query(User).filter(User.email == "campus-import@socra.test").one()
        assert imported.password_hash.startswith("pbkdf2_sha256$")


def test_ai_diagnostics_endpoint_reports_local_only_mode(client):
    admin_token = _token(client, "admin@socra.test", "Admin-Pass-12345")
    response = client.get("/api/v1/ai/diagnostics", headers={"Authorization": f"Bearer {admin_token}"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["engine"]["mode"] == "local"
    assert data["engine"]["local_only"] is True
    assert data["engine"]["cloud_fallback"] is False
    assert data["privacy"]["external_ai_requests"] is False
    assert "cpu" in data["resources"]
    assert "generation" in data["models"] and "embedding" in data["models"]


def test_local_benchmark_handles_missing_models_without_remote_fallback(client, monkeypatch):
    from types import SimpleNamespace
    from app.routers import ai as ai_router

    admin_token = _token(client, "admin@socra.test", "Admin-Pass-12345")
    unavailable = {
        "daemon_available": False,
        "chat_model_available": False,
        "embedding_model_available": False,
        "chat_model": "qwen3:8b",
        "embedding_model": "nomic-embed-text",
    }
    fake_engine = SimpleNamespace(
        provider_name="ollama",
        status=lambda: {
            "mode": "local",
            "provider_status": {"chat": unavailable, "embeddings": unavailable},
        },
    )
    monkeypatch.setattr(ai_router, "get_ai_engine", lambda: fake_engine)
    response = client.post(
        "/api/v1/ai/benchmark",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"include_chat": True, "include_embeddings": True},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["mode"] == "local"
    assert data["chat"]["success"] is False
    assert data["embeddings"]["success"] is False
    assert "cloud" not in data["note"].lower()
