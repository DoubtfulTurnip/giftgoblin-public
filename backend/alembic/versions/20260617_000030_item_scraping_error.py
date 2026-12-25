"""Add scraping_error column to items table

Revision ID: 20260617_000030
Revises: 20260409_000029
Create Date: 2026-06-17
"""
from alembic import op
import sqlalchemy as sa

revision = '20260617_000030'
down_revision = '20260409_000029'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('items', sa.Column('scraping_error', sa.Text(), nullable=True))


def downgrade():
    op.drop_column('items', 'scraping_error')
