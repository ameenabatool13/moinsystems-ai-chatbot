import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def now_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Operational tables ----------

class ChatSession(Base):
    __tablename__ = "chat_session"

    id: Mapped[uuid.UUID] = uuid_pk()
    session_token: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    started_at: Mapped[datetime] = now_col()
    last_activity_at: Mapped[datetime] = now_col()
    source_page: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="active", server_default="active")
    lead_state: Mapped[dict | None] = mapped_column(JSONB)
    lead_data: Mapped[dict | None] = mapped_column(JSONB)


class ChatMessage(Base):
    __tablename__ = "chat_message"

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_session.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = now_col()


class LeadSubmission(Base):
    """Temporary lead record used only to send the notification email. No CRM."""

    __tablename__ = "lead_submission"
    __table_args__ = (UniqueConstraint("session_id", name="uq_lead_session"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_session.id", ondelete="CASCADE"), index=True
    )
    full_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    contact_number: Mapped[str | None] = mapped_column(String(50))
    company_name: Mapped[str | None] = mapped_column(String(200))
    project_summary: Mapped[str | None] = mapped_column(Text)
    service_interest: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    timeline: Mapped[str | None] = mapped_column(String(200))
    budget_range: Mapped[str | None] = mapped_column(String(200))
    source_page: Mapped[str | None] = mapped_column(Text)
    conversation_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = now_col()


class EmailNotification(Base):
    __tablename__ = "email_notification"

    id: Mapped[uuid.UUID] = uuid_pk()
    lead_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lead_submission.id", ondelete="CASCADE"), index=True
    )
    recipient: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = now_col()


# ---------- RAG tables ----------

class KnowledgeDocument(Base):
    """One row per dataset version."""

    __tablename__ = "knowledge_document"
    __table_args__ = (UniqueConstraint("source_name", "version", name="uq_doc_source_version"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    source_name: Mapped[str] = mapped_column(String(255))
    version: Mapped[str] = mapped_column(String(64))
    source_uri: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="draft", server_default="draft")
    created_at: Mapped[datetime] = now_col()


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunk"
    __table_args__ = (
        UniqueConstraint("document_id", "record_id", name="uq_chunk_doc_record"),
        Index(
            "ix_knowledge_chunk_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_document.id", ondelete="CASCADE"), index=True
    )
    record_id: Mapped[str] = mapped_column(String(128), index=True)  # e.g. "faq_001"
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(get_settings().embedding_dim))
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    intents: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    meta: Mapped[dict | None] = mapped_column("metadata", JSONB)
    created_at: Mapped[datetime] = now_col()
    updated_at: Mapped[datetime] = now_col()