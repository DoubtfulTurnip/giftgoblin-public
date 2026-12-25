"""Link Secret Santa participants to existing accounts by email

Revision ID: 20261119_000042
Revises: 20261119_000041
Create Date: 2026-11-19
"""
from alembic import op

from app.services.santa_backfill import link_participants_by_email

revision = '20261119_000042'
down_revision = '20261119_000041'
branch_labels = None
depends_on = None


def upgrade() -> None:
    link_participants_by_email(op.get_bind())


def downgrade() -> None:
    pass
