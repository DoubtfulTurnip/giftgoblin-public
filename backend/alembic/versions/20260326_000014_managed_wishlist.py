"""Add managed_for_name to wishlists table.

Revision ID: 20260326_000014
Revises: 20260326_000013
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000014'
down_revision = '20260326_000013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('wishlists', sa.Column('managed_for_name', sa.String(100), nullable=True))


def downgrade():
    op.drop_column('wishlists', 'managed_for_name')
