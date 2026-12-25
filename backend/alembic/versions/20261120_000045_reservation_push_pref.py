"""Let users turn reservation reminder push notifications on and off

Revision ID: 20261120_000045
Revises: 20261120_000044
Create Date: 2026-11-20
"""
from alembic import op
import sqlalchemy as sa

revision = '20261120_000045'
down_revision = '20261120_000044'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('notify_reservation_push', sa.Boolean(), nullable=False, server_default='true'),
    )


def downgrade() -> None:
    op.drop_column('users', 'notify_reservation_push')
