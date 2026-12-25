"""Add target_price to item_watches

Revision ID: 20261023_000038
Revises: 20261003_000037
Create Date: 2026-10-23
"""
from alembic import op
import sqlalchemy as sa

revision = '20261023_000038'
down_revision = '20261003_000037'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('item_watches', sa.Column('target_price', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('item_watches', 'target_price')
