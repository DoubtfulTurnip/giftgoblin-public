"""Add profile_visible flag to users

Revision ID: 20260330_000024
Revises: 20260330_000023
Create Date: 2026-03-30
"""
from alembic import op
import sqlalchemy as sa

revision = '20260330_000024'
down_revision = '20260330_000023'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users',
        sa.Column('profile_visible', sa.Boolean(), nullable=False, server_default='true')
    )


def downgrade():
    op.drop_column('users', 'profile_visible')
