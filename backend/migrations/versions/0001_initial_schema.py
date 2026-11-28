"""Initial SOCRA schema baseline.

The model metadata is used for the initial empty installation. Existing MVP
installations are safely stamped after metadata.create_all during startup.
Future schema changes must use explicit Alembic revisions.
"""
from alembic import op

from app.db import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
