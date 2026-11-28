"""Add user-owned conversations with optional course/document grounding.

This is additive: existing SOCRA tables and records are left unchanged.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_multi_document_chat"
down_revision = "0002_durable_jobs_auth_limits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if not inspector.has_table("study_chat_sessions"):
        op.create_table(
            "study_chat_sessions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("course_id", sa.String(length=36), sa.ForeignKey("courses.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(length=240), nullable=False, server_default="Nouvelle conversation"),
            sa.Column("document_ids", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    inspector = inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("study_chat_sessions")}
    if "ix_study_chat_sessions_user_id" not in indexes:
        op.create_index("ix_study_chat_sessions_user_id", "study_chat_sessions", ["user_id"])
    if "ix_study_chat_user_updated" not in indexes:
        op.create_index("ix_study_chat_user_updated", "study_chat_sessions", ["user_id", "updated_at"])
    if "ix_study_chat_course" not in indexes:
        op.create_index("ix_study_chat_course", "study_chat_sessions", ["course_id"])

    inspector = inspect(bind)
    if not inspector.has_table("study_chat_messages"):
        op.create_table(
            "study_chat_messages",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("session_id", sa.String(length=36), sa.ForeignKey("study_chat_sessions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("sources", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    inspector = inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("study_chat_messages")}
    if "ix_study_chat_messages_session_id" not in indexes:
        op.create_index("ix_study_chat_messages_session_id", "study_chat_messages", ["session_id"])
    if "ix_study_chat_message_session_time" not in indexes:
        op.create_index("ix_study_chat_message_session_time", "study_chat_messages", ["session_id", "created_at"])


def downgrade() -> None:
    # Only newly introduced chat tables are removed; no SOCRA course/user or
    # document records are touched by this downgrade.
    bind = op.get_bind()
    inspector = inspect(bind)
    if inspector.has_table("study_chat_messages"):
        op.drop_table("study_chat_messages")
    inspector = inspect(bind)
    if inspector.has_table("study_chat_sessions"):
        op.drop_table("study_chat_sessions")
