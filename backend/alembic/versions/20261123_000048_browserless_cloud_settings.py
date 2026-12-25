"""Browserless Cloud fetch-tier settings

Revision ID: 20261123_000048
Revises: 20261120_000047
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa

revision = '20261123_000048'
down_revision = '20261120_000047'
branch_labels = None
depends_on = None

COLUMNS = (
    'browserless_cloud_url',
    'browserless_cloud_token',
    'browserless_cloud_proxy',
    'browserless_cloud_proxy_country',
    'browserless_cloud_mode',
)


def upgrade() -> None:
    for name in COLUMNS:
        op.add_column('app_settings', sa.Column(name, sa.String(), nullable=True))


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column('app_settings', name)
