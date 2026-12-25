"""Let owners and co-owners record who bought an item

Revision ID: 20261119_000043
Revises: 20261119_000042
Create Date: 2026-11-19
"""
from alembic import op
import sqlalchemy as sa

revision = '20261119_000043'
down_revision = '20261119_000042'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('items', sa.Column('bought_by_name', sa.String(length=100), nullable=True))
    op.add_column('items', sa.Column('bought_by_email', sa.String(length=254), nullable=True))
    op.add_column('items', sa.Column('bought_marked_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('items', 'bought_marked_at')
    op.drop_column('items', 'bought_by_email')
    op.drop_column('items', 'bought_by_name')
