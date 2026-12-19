"""add session lead state and partial lead support

Revision ID: day5_session_lead_state
Revises: 5fec6fb4f9fa
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "day5_session_lead_state"
down_revision = "5fec6fb4f9fa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_session", sa.Column("lead_state", postgresql.JSONB(), nullable=True))
    op.add_column("chat_session", sa.Column("lead_data", postgresql.JSONB(), nullable=True))
    op.alter_column("lead_submission", "full_name", existing_type=sa.String(200), nullable=True)
    op.alter_column("lead_submission", "email", existing_type=sa.String(320), nullable=True)
    op.alter_column("lead_submission", "contact_number", existing_type=sa.String(50), nullable=True)


def downgrade() -> None:
    op.alter_column("lead_submission", "email", existing_type=sa.String(320), nullable=False)
    op.alter_column("lead_submission", "full_name", existing_type=sa.String(200), nullable=False)
    op.alter_column("lead_submission", "contact_number", existing_type=sa.String(50), nullable=False)
    op.drop_column("chat_session", "lead_data")
    op.drop_column("chat_session", "lead_state")
