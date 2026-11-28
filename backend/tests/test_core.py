from app.security import hash_password, verify_password
from app.services.pdf_ingestion import chunk_page, make_chunks, sha256_bytes
from app.services.rag import _cosine, _lexical_score
from app.services.bigbluebutton import _checksum


def test_password_hash_roundtrip_and_wrong_password():
    encoded = hash_password("mot-de-passe-de-test")
    assert verify_password("mot-de-passe-de-test", encoded)
    assert not verify_password("autre-mot-de-passe", encoded)


def test_pdf_chunking_has_overlap_and_page_provenance():
    text = ("Une phrase pédagogique suffisamment longue. " * 90).strip()
    segments = chunk_page(text, chunk_size=250, overlap=40)
    assert len(segments) > 2
    assert all(segments)
    data = make_chunks([(7, text)])
    assert all(item["page_number"] == 7 for item in data)
    assert [item["chunk_index"] for item in data] == list(range(len(data)))


def test_sha256_is_deterministic():
    assert sha256_bytes(b"socra") == sha256_bytes(b"socra")
    assert sha256_bytes(b"socra") != sha256_bytes(b"socra-")


def test_rag_similarity_and_keyword_fallback():
    assert _cosine([1, 0], [1, 0]) == 1.0
    assert _cosine([1, 0], [0, 1]) == 0.0
    assert _lexical_score("client WireGuard", "La VM doit posséder un client WireGuard actif.") > 0


def test_bigbluebutton_checksum_matches_documented_sha1_construction():
    import hashlib
    raw = "createattendeePW=pass&meetingID=demo&name=Classe"
    expected = hashlib.sha1(("create" + raw + "secret").encode()).hexdigest()
    assert _checksum("create", raw, "secret") == expected


def test_bigbluebutton_secret_storage_encrypts_and_decrypts(monkeypatch):
    from app.config import settings
    from app.services.secret_storage import encrypt_secret, decrypt_secret

    monkeypatch.setattr(settings, "bbb_encryption_key", "test-dedicated-key-long-enough")
    encrypted = encrypt_secret("moderator-password")
    assert encrypted.startswith("enc:v1:")
    assert encrypted != "moderator-password"
    assert decrypt_secret(encrypted) == "moderator-password"
    # Legacy plaintext database values remain readable during the transition.
    assert decrypt_secret("legacy-password") == "legacy-password"


def test_login_attempt_limiter_is_database_backed_and_returns_429(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.config import settings
    from app.db import Base
    from app.routers.auth import _consume_login_attempt, _clear_login_failures

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(settings, "login_rate_limit", 2)
    monkeypatch.setattr(settings, "login_rate_window_seconds", 900)
    keys = ("a" * 64, "b" * 64)
    try:
        with Session() as db:
            _consume_login_attempt(db, keys)
            _consume_login_attempt(db, keys)
            with pytest.raises(HTTPException) as exc:
                _consume_login_attempt(db, keys)
            assert exc.value.status_code == 429
        # A fresh Session sees the same counter: it is not process-local state.
        with Session() as db:
            with pytest.raises(HTTPException) as exc:
                _consume_login_attempt(db, keys)
            assert exc.value.status_code == 429
        # Successful authentication removes the reservation buckets.
        with Session() as db:
            _clear_login_failures(db, keys)
            _consume_login_attempt(db, keys)
    finally:
        engine.dispose()



def test_class_adaptation_uses_percentage_scale_and_latest_attempt_per_learner(monkeypatch):
    from datetime import timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.config import settings
    from app.db import Base
    from app.models import User, Course, Quiz, QuizQuestion, QuizAttempt, QuizAnswer, utcnow
    from app.services.scoring import course_class_progress

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(settings, "class_adaptation_min_learners", 3)
    monkeypatch.setattr(settings, "class_topic_weak_threshold", 60.0)
    try:
        with Session() as db:
            teacher = User(email="teacher@test.local", full_name="Teacher", role="teacher", password_hash="x")
            learners = [
                User(email=f"learner-{index}@test.local", full_name=f"Learner {index}", role="student", password_hash="x")
                for index in range(3)
            ]
            db.add_all([teacher, *learners])
            db.flush()
            course = Course(title="Cours test", created_by=teacher.id)
            db.add(course)
            db.flush()
            quiz = Quiz(course_id=course.id, title="Quiz test", created_by=teacher.id)
            db.add(quiz)
            db.flush()
            questions = [
                QuizQuestion(quiz_id=quiz.id, prompt=f"Question {index}", choices=["A", "B"], correct_index=0, topic="Notion fragile")
                for index in range(2)
            ]
            db.add_all(questions)
            db.flush()
            now = utcnow()

            # An older perfect attempt for learner 0 must not hide the latest
            # 50% result. Each learner has equal weight, regardless of history.
            old = QuizAttempt(quiz_id=quiz.id, student_id=learners[0].id, score=2, total=2, score_percent=100, submitted_at=now - timedelta(days=1))
            db.add(old)
            db.flush()
            db.add_all([
                QuizAnswer(attempt_id=old.id, question_id=question.id, selected_index=0, is_correct=True)
                for question in questions
            ])

            for index, learner in enumerate(learners):
                attempt = QuizAttempt(
                    quiz_id=quiz.id, student_id=learner.id, score=1, total=2,
                    score_percent=50, submitted_at=now + timedelta(seconds=index),
                )
                db.add(attempt)
                db.flush()
                db.add_all([
                    QuizAnswer(attempt_id=attempt.id, question_id=questions[0].id, selected_index=0, is_correct=True),
                    QuizAnswer(attempt_id=attempt.id, question_id=questions[1].id, selected_index=1, is_correct=False),
                ])
            db.commit()

            result = course_class_progress(db, course.id)
            assert result["weak_topics"] == ["Notion fragile"]
            assert result["topic_accuracy"]["Notion fragile"]["percent"] == 50.0
            assert result["topic_accuracy"]["Notion fragile"]["learners"] == 3
            assert result["latest_attempts_count"] == 3
    finally:
        engine.dispose()

def test_legacy_database_is_preserved_and_alembic_version_is_recorded(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import sessionmaker
    from app import db as db_module
    from app.config import settings
    from app.models import User

    database_file = tmp_path / "legacy-socra.db"
    url = f"sqlite:///{database_file.as_posix()}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    # Simulate an older installation whose original users table already has data.
    User.__table__.create(engine)
    Session = sessionmaker(bind=engine)
    with Session() as session:
        session.add(User(email="preserved@socra.test", full_name="Compte conservé", role="admin", password_hash="existing-hash"))
        session.commit()

    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(settings, "database_url", url)
    try:
        db_module.init_db()
        db_module.init_db()  # A second boot must be idempotent.
        inspector = inspect(engine)
        assert inspector.has_table("flashcards")
        assert inspector.has_table("flashcard_progress")
        assert inspector.has_table("study_chat_sessions")
        assert inspector.has_table("study_chat_messages")
        with engine.connect() as connection:
            preserved = connection.execute(text("SELECT email FROM users WHERE email='preserved@socra.test'")).scalar_one()
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert preserved == "preserved@socra.test"
        assert revision == "0003_multi_document_chat"
    finally:
        engine.dispose()


def test_legacy_meeting_secrets_migrate_even_without_bootstrap_admin(monkeypatch, tmp_path):
    import asyncio
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app import db as db_module, main as main_module
    from app.config import settings
    from app.db import Base
    from app.models import User, Course, Meeting
    from app.services.secret_storage import decrypt_secret

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with Session() as db:
        user = User(email="legacy-owner@socra.test", full_name="Compte historique", role="teacher", password_hash="old-hash")
        db.add(user)
        db.flush()
        course = Course(title="Cours historique", subject="Test", created_by=user.id)
        db.add(course)
        db.flush()
        meeting = Meeting(
            course_id=course.id,
            title="Salle historique",
            bbb_meeting_id="legacy-meeting",
            attendee_password="attendee-plain",
            moderator_password="moderator-plain",
            created_by=user.id,
        )
        db.add(meeting)
        db.commit()
        meeting_id = meeting.id

    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(main_module, "SessionLocal", Session)
    monkeypatch.setattr(main_module, "init_db", lambda: None)
    monkeypatch.setattr(settings, "bootstrap_admin_email", "")
    monkeypatch.setattr(settings, "bootstrap_admin_password", "")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "bbb_encryption_key", "dedicated-test-encryption-key-32chars")
    try:
        async def enter_lifespan():
            async with main_module.lifespan(None):
                pass
        asyncio.run(enter_lifespan())
        with Session() as db:
            migrated = db.get(Meeting, meeting_id)
            assert migrated.attendee_password.startswith("enc:v1:")
            assert migrated.moderator_password.startswith("enc:v1:")
            assert decrypt_secret(migrated.attendee_password) == "attendee-plain"
            assert decrypt_secret(migrated.moderator_password) == "moderator-plain"
            assert db.query(User).count() == 1  # no bootstrap account was inserted
    finally:
        engine.dispose()


def test_ocr_status_requires_both_french_and_english_language_packs(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import patch
    from app.services.pdf_ingestion import get_ocr_status

    def available_spec(_name):
        return object()

    monkeypatch.setattr("app.services.pdf_ingestion.importlib.util.find_spec", available_spec)
    monkeypatch.setattr("app.services.pdf_ingestion.shutil.which", lambda _name: "/usr/bin/tesseract")
    with patch("app.services.pdf_ingestion.subprocess.run", return_value=SimpleNamespace(
        stdout="List of available languages in /usr/share/tesseract-ocr/5/tessdata/ (2):\neng\nfra\n",
        stderr="", returncode=0,
    )):
        status = get_ocr_status()
    assert status["available"] is True
    assert status["languages"] == ["eng", "fra"]

    with patch("app.services.pdf_ingestion.subprocess.run", return_value=SimpleNamespace(
        stdout="List of available languages in /usr/share/tessdata/ (1):\neng\n",
        stderr="", returncode=0,
    )):
        status = get_ocr_status()
    assert status["available"] is False
    assert status["tesseract_available"] is True
    assert status["languages_available"] is False


def test_versioned_0001_database_receives_new_alembic_revision(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from app import db as db_module
    from app.config import settings
    from app.db import Base

    database_file = tmp_path / "versioned-legacy.db"
    url = f"sqlite:///{database_file.as_posix()}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    # Simulate a database whose deployed schema is still at the old 0001
    # revision, before the durable-job and login-bucket tables existed.
    excluded = {"document_ingestion_jobs", "login_rate_limit_buckets"}
    old_tables = [table for table in Base.metadata.sorted_tables if table.name not in excluded]
    Base.metadata.create_all(bind=engine, tables=old_tables)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version (version_num) VALUES ('0001_initial')"))

    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(settings, "database_url", url)
    try:
        db_module.init_db()
        inspector = inspect(engine)
        assert inspector.has_table("document_ingestion_jobs")
        assert inspector.has_table("login_rate_limit_buckets")
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert revision == "0003_multi_document_chat"
    finally:
        engine.dispose()


def test_hybrid_retrieval_fuses_semantic_and_lexical_rankings():
    from app.services.rag import _reciprocal_rank_fusion, _valid_vector
    semantic = [
        {"chunk_id": "a", "content": "passage A", "score": 0.91, "page_number": 1},
        {"chunk_id": "b", "content": "passage B", "score": 0.88, "page_number": 2},
    ]
    lexical = [
        {"chunk_id": "b", "content": "passage B", "score": 1.0, "page_number": 2},
        {"chunk_id": "c", "content": "passage C", "score": 0.5, "page_number": 3},
    ]
    fused = _reciprocal_rank_fusion(semantic, lexical, 3)
    assert [item["chunk_id"] for item in fused] == ["b", "a", "c"]
    assert fused[0]["semantic_score"] == 0.88
    assert fused[0]["lexical_score"] == 1.0
    assert _valid_vector([0.0] * 768)
    assert not _valid_vector([float("nan")] * 768)
    assert not _valid_vector([0.0, 1.0])


def test_password_verifier_accepts_campus_scrypt_and_current_hash():
    import base64
    import hashlib
    from app.security import hash_password, verify_password

    password = "Campus-Password-123"
    salt = b"1234567890abcdef"
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    b64 = lambda value: base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
    campus_hash = f"scrypt$16384$8$1${b64(salt)}${b64(digest)}"
    assert verify_password(password, campus_hash)
    assert not verify_password("incorrect", campus_hash)
    current_hash = hash_password(password)
    assert verify_password(password, current_hash)


def test_alembic_upgrade_from_revision_0002_adds_only_chat_tables(monkeypatch, tmp_path):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text
    from app import db as db_module
    from app.config import settings
    from app.db import Base

    database_file = tmp_path / "socra-at-0002.db"
    url = f"sqlite:///{database_file.as_posix()}"
    engine = create_engine(url)
    chat_tables = {"study_chat_sessions", "study_chat_messages"}
    existing_tables = [table for table in Base.metadata.sorted_tables if table.name not in chat_tables]
    Base.metadata.create_all(bind=engine, tables=existing_tables)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"))
        connection.execute(text("INSERT INTO alembic_version(version_num) VALUES ('0002_durable_jobs_auth_limits')"))

    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(settings, "database_url", url)
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    try:
        command.upgrade(config, "head")
        inspector = inspect(engine)
        assert inspector.has_table("study_chat_sessions")
        assert inspector.has_table("study_chat_messages")
        with engine.connect() as connection:
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == "0003_multi_document_chat"
    finally:
        engine.dispose()
