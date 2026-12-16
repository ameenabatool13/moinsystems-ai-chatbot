from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import KnowledgeChunk, KnowledgeDocument
from app.db.session import get_engine
from app.rag.embeddings import embed_texts
from app.rag.loader import load_jsonl
from app.rag.normalize import content_hash, normalize

SOURCE_NAME = "MoinSystems AI Public Website RAG Dataset"


class IngestionError(Exception):
    """Raised when the dataset cannot be ingested."""


def ingest(path: Path) -> dict:
    # 1. Load and validate. Any error stops everything before the database is touched.
    records, errors = load_jsonl(path)
    if errors:
        raise IngestionError(f"{len(errors)} validation error(s). First: {errors[0]}")
    if not records:
        raise IngestionError("The dataset file contains no records")
    records = [normalize(r) for r in records]

    versions = {r.metadata.get("dataset_version") for r in records}
    if len(versions) != 1 or None in versions:
        raise IngestionError("Every record must carry the same dataset_version")
    version = versions.pop()

    settings = get_settings()
    salt = f"{settings.embedding_provider}|{settings.embedding_model}|{settings.embedding_dim}"

    with Session(get_engine()) as session:
        # 2. Find or create the document row for this dataset version
        document = session.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.source_name == SOURCE_NAME,
                KnowledgeDocument.version == version,
            )
        )
        if document is None:
            document = KnowledgeDocument(
                source_name=SOURCE_NAME,
                version=version,
                source_uri=str(path),
                status="draft",
            )
            session.add(document)
            session.flush()

        # 3. What is already stored for this version?
        existing = {
            chunk.record_id: chunk
            for chunk in session.scalars(
                select(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)
            )
        }

        # 4. Decide which records need a new embedding
        to_embed = []
        unchanged = 0
        for record in records:
            new_hash = content_hash(record, salt)
            current = existing.get(record.id)
            if current is not None and current.content_hash == new_hash:
                unchanged += 1
            else:
                to_embed.append((record, new_hash))

        vectors = embed_texts([record.text for record, _ in to_embed]) if to_embed else []

        # 5. Insert new chunks, update changed ones
        created = updated = 0
        for (record, new_hash), vector in zip(to_embed, vectors):
            meta = {
                **record.metadata,
                "source": SOURCE_NAME,
                "version": version,
                "record_id": record.id,
                "embedding_provider": settings.embedding_provider,
                "embedding_model": settings.embedding_model,
            }
            chunk = existing.get(record.id)
            if chunk is None:
                session.add(
                    KnowledgeChunk(
                        document_id=document.id,
                        record_id=record.id,
                        title=record.title,
                        content=record.text,
                        content_hash=new_hash,
                        embedding=vector,
                        category=record.category,
                        tags=record.tags,
                        intents=record.intents,
                        meta=meta,
                    )
                )
                created += 1
            else:
                chunk.title = record.title
                chunk.content = record.text
                chunk.content_hash = new_hash
                chunk.embedding = vector
                chunk.category = record.category
                chunk.tags = record.tags
                chunk.intents = record.intents
                chunk.meta = meta
                chunk.updated_at = datetime.now(timezone.utc)
                updated += 1

        # 6. Remove chunks whose record is no longer in the file
        current_ids = {record.id for record in records}
        removed = 0
        for record_id, chunk in existing.items():
            if record_id not in current_ids:
                session.delete(chunk)
                removed += 1

        document.status = "active"
        session.commit()

    return {
        "version": version,
        "total": len(records),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "removed": removed,
    }