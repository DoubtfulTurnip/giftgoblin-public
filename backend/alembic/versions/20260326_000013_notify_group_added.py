"""Add notify_group_added to users table.

Revision ID: 20260326_000013
Revises: 20260326_000012
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000013'
down_revision = '20260326_000012'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'users',
        sa.Column('notify_group_added', sa.Boolean(), nullable=False, server_default='true')
    )


def downgrade():
    op.drop_column('users', 'notify_group_added')
