"""Durable PDF ingestion jobs and shared login rate-limit buckets.

The initial baseline migration uses SQLAlchemy metadata.create_all. That means
new installations may already contain these tables when this revision runs.
The guards keep the revision idempotent while allowing databases previously
stamped at 0001 to receive the new tables.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_durable_jobs_auth_limits"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if not inspector.has_table("document_ingestion_jobs"):
        op.create_table(
            "document_ingestion_jobs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("document_id", sa.String(length=36), sa.ForeignKey("course_documents.id", ondelete="CASCADE"), nullable=False),
            sa.Column("action", sa.String(length=20), nullable=False, server_default="ingest"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("error", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        )
    inspector = inspect(bind)
    job_indexes = {item["name"] for item in inspector.get_indexes("document_ingestion_jobs")}
    if "ix_document_ingestion_jobs_document_id" not in job_indexes:
        op.create_index("ix_document_ingestion_jobs_document_id", "document_ingestion_jobs", ["document_id"])
    if "ix_document_ingestion_jobs_status" not in job_indexes:
        op.create_index("ix_document_ingestion_jobs_status", "document_ingestion_jobs", ["status"])
    if "ix_document_jobs_status_created" not in job_indexes:
        op.create_index("ix_document_jobs_status_created", "document_ingestion_jobs", ["status", "created_at"])
    if "uq_document_jobs_one_active_per_document" not in job_indexes:
        op.create_index(
            "uq_document_jobs_one_active_per_document",
            "document_ingestion_jobs",
            ["document_id"],
            unique=True,
            postgresql_where=sa.text("status IN ('pending', 'running')"),
            sqlite_where=sa.text("status IN ('pending', 'running')"),
        )

    inspector = inspect(bind)
    if not inspector.has_table("login_rate_limit_buckets"):
        op.create_table(
            "login_rate_limit_buckets",
            sa.Column("client_key", sa.String(length=64), primary_key=True),
            sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    inspector = inspect(bind)
    rate_indexes = {item["name"] for item in inspector.get_indexes("login_rate_limit_buckets")}
    if "ix_login_rate_limit_buckets_updated_at" not in rate_indexes:
        op.create_index("ix_login_rate_limit_buckets_updated_at", "login_rate_limit_buckets", ["updated_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if inspector.has_table("login_rate_limit_buckets"):
        op.drop_table("login_rate_limit_buckets")
    if inspector.has_table("document_ingestion_jobs"):
        op.drop_table("document_ingestion_jobs")
