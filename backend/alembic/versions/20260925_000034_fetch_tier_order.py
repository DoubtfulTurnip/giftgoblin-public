"""Customisable fetch-tier order

Revision ID: 20260925_000034
Revises: 20260925_000033
Create Date: 2026-09-25
"""
from alembic import op
import sqlalchemy as sa

revision = '20260925_000034'
down_revision = '20260925_000033'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('app_settings', sa.Column('fetch_tier_order', sa.String(), nullable=True))


def downgrade():
    op.drop_column('app_settings', 'fetch_tier_order')
