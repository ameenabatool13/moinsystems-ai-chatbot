import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine
from app.rag.embeddings import embed_texts
from app.rag.loader import load_jsonl
from app.rag.normalize import normalize

PATH = Path("data/rag_dataset_v2.jsonl")
REPORT = Path("docs/ingestion_validation_report.md")
INDEX_NAME = "ix_knowledge_chunk_embedding_hnsw"


def scalar(conn, sql: str, **params):
    return conn.execute(text(sql), params).scalar()


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


def main() -> None:
    settings = get_settings()
    records, load_errors = load_jsonl(PATH)
    records = [normalize(r) for r in records]
    expected = len(records)

    checks: list[tuple[str, bool, str]] = []
    warnings: list[str] = []

    with get_engine().connect() as conn:
        total = scalar(conn, "SELECT count(*) FROM knowledge_chunk")
        distinct_ids = scalar(conn, "SELECT count(DISTINCT record_id) FROM knowledge_chunk")
        null_embeddings = scalar(
            conn, "SELECT count(*) FROM knowledge_chunk WHERE embedding IS NULL"
        )
        dims = [
            row[0]
            for row in conn.execute(
                text(
                    "SELECT DISTINCT vector_dims(embedding) FROM knowledge_chunk "
                    "WHERE embedding IS NOT NULL"
                )
            )
        ]
        missing_required = scalar(
            conn,
            "SELECT count(*) FROM knowledge_chunk WHERE "
            "coalesce(category, '') = '' OR title = '' OR content = '' OR "
            "metadata IS NULL OR metadata->>'record_id' IS NULL OR "
            "metadata->>'version' IS NULL OR metadata->>'source' IS NULL",
        )
        empty_tags = scalar(
            conn,
            "SELECT count(*) FROM knowledge_chunk "
            "WHERE tags IS NULL OR cardinality(tags) = 0",
        )
        empty_intents = scalar(
            conn,
            "SELECT count(*) FROM knowledge_chunk "
            "WHERE intents IS NULL OR cardinality(intents) = 0",
        )
        gap_records = [
            row[0]
            for row in conn.execute(
                text(
                    "SELECT record_id FROM knowledge_chunk "
                    "WHERE metadata->>'data_status' = 'requires_verified_source_material' "
                    "ORDER BY record_id"
                )
            )
        ]
        documents = conn.execute(
            text("SELECT version, status FROM knowledge_document")
        ).all()
        has_index = scalar(
            conn, "SELECT count(*) FROM pg_indexes WHERE indexname = :name", name=INDEX_NAME
        )

        # Similarity: each sampled record's own text should find itself first
        sample = records[::10]
        similarity_ok = True
        similarity_detail = []
        for record in sample:
            query_vector = embed_texts([record.text])[0]
            row = conn.execute(
                text(
                    "SELECT record_id, embedding <=> CAST(:q AS vector) AS distance "
                    "FROM knowledge_chunk ORDER BY distance LIMIT 1"
                ),
                {"q": vector_literal(query_vector)},
            ).first()
            found = row is not None and row[0] == record.id and row[1] < 1e-6
            similarity_ok = similarity_ok and found
            similarity_detail.append(f"{record.id}->{row[0] if row else None}")

    checks.append(("JSONL parses with no errors", not load_errors, f"{len(load_errors)} error(s)"))
    checks.append(("Chunk count matches dataset", total == expected, f"{total} in DB, {expected} in file"))
    checks.append(("No duplicate record IDs", distinct_ids == total, f"{distinct_ids} distinct of {total}"))
    checks.append(("No null embeddings", null_embeddings == 0, f"{null_embeddings} null"))
    checks.append(
        (
            "Vector dimensions match settings",
            dims == [settings.embedding_dim],
            f"found {dims}, expected {settings.embedding_dim}",
        )
    )
    checks.append(("Required metadata present", missing_required == 0, f"{missing_required} chunk(s) incomplete"))
    checks.append(
        (
            "Dataset version recorded",
            len(documents) >= 1 and all(d[1] == "active" for d in documents),
            ", ".join(f"{d[0]} ({d[1]})" for d in documents) or "none",
        )
    )
    checks.append(("HNSW index exists", has_index == 1, INDEX_NAME))
    checks.append(
        (
            "Similarity query returns the right record",
            similarity_ok,
            f"{len(sample)} sampled: " + ", ".join(similarity_detail[:3]) + " ...",
        )
    )

    if settings.embedding_provider == "fake":
        warnings.append(
            "Embeddings were made with the FAKE provider. They are valid for testing "
            "the pipeline only. Re-run ingestion with a real provider before retrieval."
        )
    if empty_tags:
        warnings.append(f"{empty_tags} chunk(s) have no tags.")
    if empty_intents:
        warnings.append(f"{empty_intents} chunk(s) have no intents.")
    if gap_records:
        warnings.append(
            "Records flagged requires_verified_source_material: " + ", ".join(gap_records)
        )

    # ---- print ----
    for name, passed, detail in checks:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")
    for warning in warnings:
        print("[WARN]", warning)

    # ---- write the report ----
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Ingestion Validation Report",
        "",
        f"- Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- Dataset file: {PATH.name}",
        f"- Embedding provider/model: {settings.embedding_provider} / {settings.embedding_model} "
        f"({settings.embedding_dim} dimensions)",
        "",
        "## Checks",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for name, passed, detail in checks:
        lines.append(f"| {name} | {'PASS' if passed else 'FAIL'} | {detail} |")
    lines += ["", "## Warnings", ""]
    lines += [f"- {w}" for w in warnings] or ["- None"]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report written to {REPORT}")

    if not all(passed for _, passed, _ in checks):
        sys.exit(1)


if __name__ == "__main__":
    main()