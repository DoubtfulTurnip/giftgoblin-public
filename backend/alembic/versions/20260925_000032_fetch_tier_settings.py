"""Fetch tier settings

Revision ID: 20260925_000032
Revises: 20260713_000031
Create Date: 2026-09-25
"""
from alembic import op
import sqlalchemy as sa

revision = '20260925_000032'
down_revision = '20260713_000031'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('app_settings', sa.Column('byparr_url', sa.String(), nullable=True))


def downgrade():
    op.drop_column('app_settings', 'byparr_url')
