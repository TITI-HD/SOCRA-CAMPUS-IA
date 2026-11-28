from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import User, Course, CourseDocument, DocumentChunk
from app.services.rag import retrieve_chunks


def test_retrieval_returns_only_requested_top_k_and_preserves_citations():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        user = User(email="rag@example.test", full_name="RAG Test", role="teacher", password_hash="test")
        db.add(user)
        db.flush()
        course = Course(title="Cours RAG", subject="Réseau", created_by=user.id)
        db.add(course)
        db.flush()
        document = CourseDocument(
            course_id=course.id, filename="reseau.pdf", storage_path="/tmp/reseau.pdf",
            sha256="a" * 64, uploaded_by=user.id, status="text_extracted_no_embeddings",
        )
        db.add(document)
        db.flush()
        db.add_all([
            DocumentChunk(
                course_id=course.id, document_id=document.id, page_number=i + 1,
                chunk_index=0, topic="VPN", content=("WireGuard configure un tunnel VPN sécurisé. " if i < 8 else "Ansible automatise la configuration."),
                embedding=None,
            )
            for i in range(12)
        ])
        db.commit()
        found = retrieve_chunks(db, course.id, "WireGuard VPN", top_k=3)
        assert len(found) == 3
        assert all("WireGuard" in item["content"] for item in found)
        assert all(item["citation"].endswith(f"page {item['page_number']}") for item in found)
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
