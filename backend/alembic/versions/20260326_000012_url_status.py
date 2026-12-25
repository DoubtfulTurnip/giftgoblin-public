"""Add url_status and url_last_checked to items table.

Revision ID: 20260326_000012
Revises: 20260326_000011
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000012'
down_revision = '20260326_000011'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('items', sa.Column('url_status', sa.String(16), nullable=True))
    op.add_column('items', sa.Column('url_last_checked', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('items', 'url_last_checked')
    op.drop_column('items', 'url_status')
