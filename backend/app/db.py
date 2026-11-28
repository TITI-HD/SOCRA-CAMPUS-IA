import json
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.types import UserDefinedType
from sqlalchemy.ext.compiler import compiles

try:
    from pgvector.sqlalchemy import Vector as PgVector
except ImportError:  # lightweight SQLite fallback for local automated tests
    PgVector = None

from .config import settings


class Base(DeclarativeBase):
    pass


class Vector768(UserDefinedType):
    """pgvector type in PostgreSQL; JSON text fallback for SQLite unit tests."""
    cache_ok = True

    def __init__(self, dimensions: int = 768):
        self.dimensions = dimensions

    def get_col_spec(self, **kw: Any) -> str:
        return f"VECTOR({self.dimensions})"

    def bind_processor(self, dialect):
        if dialect.name == "sqlite":
            return lambda value: json.dumps(value) if value is not None else None
        return lambda value: "[" + ",".join(f"{float(x):.9g}" for x in value) + "]" if value is not None else None

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, list):
                return value
            try:
                parsed = json.loads(value) if dialect.name == "sqlite" else value
                if isinstance(parsed, str):
                    parsed = parsed.strip("[]")
                    return [float(x) for x in parsed.split(",") if x.strip()]
                return [float(x) for x in parsed]
            except Exception:
                return None
        return process


@compiles(Vector768, "sqlite")
def compile_vector_sqlite(type_, compiler, **kw):
    return "TEXT"


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine: Engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _assert_legacy_columns_compatible() -> None:
    """Refuse to stamp an unversioned DB when create_all cannot add old columns."""
    inspector = inspect(engine)
    incompatible: dict[str, list[str]] = {}
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        present = {column["name"] for column in inspector.get_columns(table.name)}
        missing = [column.name for column in table.columns if column.name not in present]
        if missing:
            incompatible[table.name] = missing
    if incompatible:
        details = "; ".join(f"{table}: {', '.join(columns)}" for table, columns in incompatible.items())
        raise RuntimeError(
            "La base SOCRA non versionnée contient des tables dont des colonnes attendues sont absentes. "
            "Aucune version Alembic n'a été inscrite afin d'éviter une migration trompeuse. "
            f"Colonnes à migrer explicitement : {details}"
        )


def init_db() -> None:
    """Initialize the schema and apply tracked migrations on subsequent starts.

    The first Alembic revision bootstraps a fresh database. Databases created by
    earlier MVP builds are detected, augmented with newly introduced tables,
    then stamped at the baseline so user data is not dropped or recreated.
    """
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    from . import models  # noqa: F401 - register model metadata
    from alembic import command
    from alembic.config import Config

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

    inspector = inspect(engine)
    if inspector.has_table("alembic_version"):
        command.upgrade(alembic_config, "head")
    elif inspector.has_table("users"):
        # Legacy, unversioned database: create only absent tables, mark it at
        # the known baseline, then let Alembic apply every newer revision. Do
        # not stamp directly at head: that would silently skip new migrations.
        Base.metadata.create_all(bind=engine)
        _assert_legacy_columns_compatible()
        command.stamp(alembic_config, "0001_initial")
        command.upgrade(alembic_config, "head")
    else:
        command.upgrade(alembic_config, "head")

    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw ON document_chunks USING hnsw (embedding vector_cosine_ops)"))
