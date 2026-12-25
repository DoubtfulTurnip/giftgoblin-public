"""Add backup_schedule to app_settings

Revision ID: 20260330_000025
Revises: 20260330_000024
Create Date: 2026-03-30
"""
from alembic import op
import sqlalchemy as sa

revision = '20260330_000025'
down_revision = '20260330_000024'
branch_labels = None
depends_on = None

ALLOWED = ('disabled', 'daily', 'weekly', 'monthly')


def upgrade():
    op.add_column('app_settings',
        sa.Column('backup_schedule', sa.String(20), nullable=False, server_default='disabled')
    )


def downgrade():
    op.drop_column('app_settings', 'backup_schedule')
