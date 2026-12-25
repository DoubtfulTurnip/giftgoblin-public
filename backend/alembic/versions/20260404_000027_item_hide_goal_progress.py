"""Add hide_goal_progress column to items

Revision ID: 20260404_000027
Revises: 20260331_000026
Create Date: 2026-04-04
"""
from alembic import op
import sqlalchemy as sa

revision = '20260404_000027'
down_revision = '20260331_000026'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('items', sa.Column(
        'hide_goal_progress', sa.Boolean(), nullable=False, server_default='true'
    ))


def downgrade():
    op.drop_column('items', 'hide_goal_progress')
