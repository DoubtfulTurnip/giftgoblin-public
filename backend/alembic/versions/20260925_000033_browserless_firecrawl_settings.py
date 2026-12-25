"""Browserless and Firecrawl fetch-tier settings

Revision ID: 20260925_000033
Revises: 20260925_000032
Create Date: 2026-09-25
"""
from alembic import op
import sqlalchemy as sa

revision = '20260925_000033'
down_revision = '20260925_000032'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('app_settings', sa.Column('browserless_url', sa.String(), nullable=True))
    op.add_column('app_settings', sa.Column('browserless_token', sa.String(), nullable=True))
    op.add_column('app_settings', sa.Column('firecrawl_url', sa.String(), nullable=True))
    op.add_column('app_settings', sa.Column('firecrawl_api_key', sa.String(), nullable=True))


def downgrade():
    op.drop_column('app_settings', 'firecrawl_api_key')
    op.drop_column('app_settings', 'firecrawl_url')
    op.drop_column('app_settings', 'browserless_token')
    op.drop_column('app_settings', 'browserless_url')
