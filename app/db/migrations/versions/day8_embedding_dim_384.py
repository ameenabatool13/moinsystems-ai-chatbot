"""switch knowledge_chunk.embedding to 384 dimensions for the local embedding model

The existing vectors (1536 dimensions, from the OpenAI model) cannot be converted, so they are cleared.
Run `python -m scripts.ingest_rag` afterwards to embed every record again.

Revision ID: day8_embedding_dim_384
Revises: day5_session_lead_state
"""

from alembic import op

revision = "day8_embedding_dim_384"
down_revision = "day5_session_lead_state"
branch_labels = None
depends_on = None

INDEX = "ix_knowledge_chunk_embedding_hnsw"


def _change_dimension(dim: int) -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX}")
    op.execute("UPDATE knowledge_chunk SET embedding = NULL")
    op.execute(f"ALTER TABLE knowledge_chunk ALTER COLUMN embedding TYPE vector({dim})")
    op.execute(f"CREATE INDEX IF NOT EXISTS {INDEX} ON knowledge_chunk USING hnsw (embedding vector_cosine_ops)")


def upgrade() -> None:
    _change_dimension(384)


def downgrade() -> None:
    _change_dimension(1536)
