import logging
from dataclasses import dataclass, field

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine
from app.rag.embeddings import embed_texts
from app.rag.normalize import clean_text
from app.rag.query import build_search_query

logger = logging.getLogger("rag.retriever")

MAX_QUERY_CHARS = 500


@dataclass(frozen=True)
class RetrievedChunk:
    record_id: str
    title: str
    category: str | None
    content: str
    score: float
    metadata: dict = field(default_factory=dict)


@dataclass
class RetrievalResult:
    query: str
    # Chunks that passed the threshold. These may go into the prompt.
    chunks: list[RetrievedChunk]
    # Everything the search returned, including weak matches. For debugging only.
    candidates: list[RetrievedChunk]

    @property
    def no_context(self) -> bool:
        return not self.chunks


def prepare_query(query: str) -> str:
    """Clean whitespace and cap the length so one huge message can't blow up the search."""
    return clean_text(query)[:MAX_QUERY_CHARS]


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


def retrieve(
    query: str,
    *,
    history: list[dict] | None = None,
    top_k: int | None = None,
    min_score: float | None = None,
    category: str | None = None,
) -> RetrievalResult:
    settings = get_settings()
    top_k = top_k if top_k is not None else settings.retrieval_top_k
    min_score = min_score if min_score is not None else settings.retrieval_min_score

    prepared = prepare_query(build_search_query(query, history))
    if not prepared:
        return RetrievalResult(query="", chunks=[], candidates=[])

    query_vector = embed_texts([prepared])[0]

    sql = """
        SELECT c.record_id, c.title, c.category, c.content, c.metadata,
               1 - (c.embedding <=> CAST(:q AS vector)) AS score
        FROM knowledge_chunk c
        JOIN knowledge_document d ON d.id = c.document_id
        WHERE d.status = 'active'
          AND (CAST(:category AS text) IS NULL OR c.category = CAST(:category AS text))
        ORDER BY c.embedding <=> CAST(:q AS vector)
        LIMIT :k
    """
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(sql),
            {"q": _vector_literal(query_vector), "category": category, "k": top_k},
        ).mappings().all()

    candidates = [
        RetrievedChunk(
            record_id=row["record_id"],
            title=row["title"],
            category=row["category"],
            content=row["content"],
            score=float(row["score"]),
            metadata=row["metadata"] or {},
        )
        for row in rows
    ]
    chunks = [c for c in candidates if c.score >= min_score]

    # Internal trace only. Never shown to visitors.
    logger.info(
        "retrieval top_k=%s min_score=%s category=%s kept=%s/%s results=%s",
        top_k,
        min_score,
        category,
        len(chunks),
        len(candidates),
        [(c.record_id, round(c.score, 3)) for c in candidates],
    )

    return RetrievalResult(query=prepared, chunks=chunks, candidates=candidates)