"""add hnsw index on knowledge chunk embedding

Revision ID: 5fec6fb4f9fa
Revises: 7534d0d480fd
Create Date: 2026-12-16 14:20:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '5fec6fb4f9fa'
down_revision: Union[str, Sequence[str], None] = '7534d0d480fd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_knowledge_chunk_embedding_hnsw "
        "ON knowledge_chunk USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunk_embedding_hnsw")