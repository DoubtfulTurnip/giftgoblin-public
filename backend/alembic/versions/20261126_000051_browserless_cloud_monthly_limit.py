"""Browserless Cloud monthly fetch limit

Revision ID: 20261126_000051
Revises: 20261124_000050
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20261126_000051'
down_revision = '20261124_000050'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('app_settings', sa.Column('browserless_cloud_monthly_limit', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('app_settings', 'browserless_cloud_monthly_limit')
