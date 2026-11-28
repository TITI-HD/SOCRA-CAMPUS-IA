import math
import re
from sqlalchemy import case, func, or_, text, bindparam
from sqlalchemy.orm import Session

from ..config import settings
from ..db import engine  # retained as a compatibility hook for existing fixtures
from ..models import DocumentChunk
from .ollama_client import OllamaClient, OllamaUnavailable

_TOKEN_RE = re.compile(r"[a-zà-ÿ0-9_]{3,}", re.IGNORECASE)
_MAX_LOCAL_CANDIDATES = 500
_RRF_K = 60


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _lexical_score(query: str, content: str) -> float:
    tokens = {token for token in _TOKEN_RE.findall(query.lower())}
    if not tokens:
        return 0.0
    words = set(_TOKEN_RE.findall(content.lower()))
    return len(tokens & words) / len(tokens)


def _as_result(row, score: float) -> dict:
    return {
        "chunk_id": row.id,
        "document_id": row.document_id,
        "page_number": row.page_number,
        "chunk_index": row.chunk_index,
        "topic": row.topic,
        "content": row.content,
        "score": round(float(score), 4),
        "citation": f"{row.topic} — page {row.page_number}",
    }


def _lexical_retrieve(db: Session, course_id: str, query: str, top_k: int, document_ids: list[str] | None = None) -> list[dict]:
    tokens = sorted(set(_TOKEN_RE.findall(query.lower())))[:12]
    base = db.query(DocumentChunk).filter(DocumentChunk.course_id == course_id)
    if document_ids is not None:
        if not document_ids:
            return []
        base = base.filter(DocumentChunk.document_id.in_(document_ids))
    if not tokens:
        rows = base.order_by(DocumentChunk.created_at.desc()).limit(top_k).all()
        return [_as_result(row, 0.0) for row in rows]
    expressions = [DocumentChunk.content.ilike(f"%{token}%") for token in tokens]
    score_expression = sum(case((expression, 1), else_=0) for expression in expressions)
    query_builder = db.query(DocumentChunk, score_expression.label("match_count")).filter(DocumentChunk.course_id == course_id)
    if document_ids is not None:
        query_builder = query_builder.filter(DocumentChunk.document_id.in_(document_ids))
    rows = (
        query_builder
        .filter(or_(*expressions))
        .order_by(score_expression.desc(), DocumentChunk.created_at.desc())
        .limit(top_k)
        .all()
    )
    return [_as_result(chunk, float(count or 0) / len(tokens)) for chunk, count in rows]


def _reciprocal_rank_fusion(semantic: list[dict], lexical: list[dict], limit: int) -> list[dict]:
    """Merge independent semantic and lexical rankings without score-scale bias."""
    combined: dict[str, dict] = {}
    for source_name, rows in (("semantic", semantic), ("lexical", lexical)):
        for rank, item in enumerate(rows, start=1):
            chunk_id = item["chunk_id"]
            target = combined.setdefault(chunk_id, {**item, "semantic_score": None, "lexical_score": None, "_rrf": 0.0})
            target[f"{source_name}_score"] = item.get("score", 0.0)
            target["_rrf"] += 1.0 / (_RRF_K + rank)
            # Preserve the freshest full payload if both rankings return it.
            target.update({key: item[key] for key in ("document_id", "page_number", "chunk_index", "topic", "content", "citation") if key in item})
    ranked = sorted(combined.values(), key=lambda item: item["_rrf"], reverse=True)
    output = []
    for item in ranked[:limit]:
        item["score"] = round(item.pop("_rrf"), 6)
        output.append(item)
    return output


def _valid_vector(vector) -> bool:
    return (
        isinstance(vector, (list, tuple))
        and len(vector) == settings.embedding_dimensions
        and all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in vector)
    )


def retrieve_chunks(db: Session, course_id: str, query: str, top_k: int = 5, document_ids: list[str] | None = None) -> list[dict]:
    """Bounded hybrid retrieval: pgvector + lexical RRF, or capped SQLite fallback."""
    limit = max(1, min(int(top_k), 50))
    candidate_limit = min(max(limit * 4, 20), 200)
    if document_ids is not None and not document_ids:
        return []
    base_query = db.query(DocumentChunk.id).filter(DocumentChunk.course_id == course_id)
    if document_ids is not None:
        base_query = base_query.filter(DocumentChunk.document_id.in_(document_ids))
    if not base_query.first():
        return []

    vector_query = db.query(DocumentChunk.id).filter(
        DocumentChunk.course_id == course_id,
        DocumentChunk.embedding.is_not(None),
    )
    if document_ids is not None:
        vector_query = vector_query.filter(DocumentChunk.document_id.in_(document_ids))
    has_vectors = vector_query.first() is not None
    query_vector = None
    if has_vectors:
        try:
            vectors = OllamaClient().embed([query])
            candidate = vectors[0] if vectors else None
            query_vector = candidate if _valid_vector(candidate) else None
        except OllamaUnavailable:
            query_vector = None

    dialect = db.get_bind().dialect.name
    lexical = _lexical_retrieve(db, course_id, query, candidate_limit, document_ids)
    semantic: list[dict] = []

    if dialect == "postgresql" and query_vector:
        vector_literal = "[" + ",".join(f"{float(value):.9g}" for value in query_vector) + "]"
        try:
            sql = """
                SELECT id, document_id, page_number, chunk_index, topic, content,
                       1 - (embedding <=> CAST(:vec AS vector)) AS similarity
                FROM document_chunks
                WHERE course_id = :course_id AND embedding IS NOT NULL
            """
            parameters = {"vec": vector_literal, "course_id": course_id, "limit": candidate_limit}
            if document_ids is not None:
                sql += " AND document_id IN :document_ids"
                parameters["document_ids"] = document_ids
            sql += " ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :limit"
            statement = text(sql)
            if document_ids is not None:
                statement = statement.bindparams(bindparam("document_ids", expanding=True))
            rows = db.execute(statement, parameters).mappings().all()
            semantic = [{
                "chunk_id": row["id"],
                "document_id": row["document_id"],
                "page_number": row["page_number"],
                "chunk_index": row["chunk_index"],
                "topic": row["topic"],
                "content": row["content"],
                "score": float(row["similarity"] or 0.0),
                "citation": f"{row['topic']} — page {row['page_number']}",
            } for row in rows]
        except Exception:
            # A wrong vector dimension or unavailable extension must not make
            # course search fail. The lexical path remains available.
            db.rollback()
            semantic = []
    elif dialect != "postgresql":
        # SQLite is only the deterministic test/lightweight-dev fallback.
        local_query = db.query(DocumentChunk).filter(DocumentChunk.course_id == course_id)
        if document_ids is not None:
            local_query = local_query.filter(DocumentChunk.document_id.in_(document_ids))
        candidates = (
            local_query
            .order_by(DocumentChunk.created_at.desc())
            .limit(_MAX_LOCAL_CANDIDATES)
            .all()
        )
        if query_vector:
            scored = [(_cosine(query_vector, chunk.embedding or []), chunk) for chunk in candidates if chunk.embedding]
            scored.sort(key=lambda pair: pair[0], reverse=True)
            semantic = [_as_result(chunk, score) for score, chunk in scored[:candidate_limit]]

    if semantic or lexical:
        return _reciprocal_rank_fusion(semantic, lexical, limit)
    return []
