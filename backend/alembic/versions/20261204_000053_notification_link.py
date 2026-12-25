"""Let in-app notifications carry a link to the page they are about

Revision ID: 20261204_000053
Revises: 20261204_000052
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = '20261204_000053'
down_revision = '20261204_000052'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('notifications', sa.Column('link', sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column('notifications', 'link')
