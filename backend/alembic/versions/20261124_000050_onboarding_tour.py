"""Onboarding tour state

Revision ID: 20261124_000050
Revises: 20261123_000049
Create Date: 2026-11-24
"""
from alembic import op
import sqlalchemy as sa

revision = '20261124_000050'
down_revision = '20261123_000049'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('tour_pending', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('users', sa.Column('tour_completed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'tour_completed_at')
    op.drop_column('users', 'tour_pending')
