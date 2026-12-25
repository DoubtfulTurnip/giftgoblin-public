"""Add notify_reservation_reminders to users

Revision ID: 20260327_000018
Revises: 20260327_000017
Create Date: 2026-03-27

"""
from alembic import op
import sqlalchemy as sa

revision = '20260327_000018'
down_revision = '20260327_000017'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'users',
        sa.Column(
            'notify_reservation_reminders',
            sa.Boolean(),
            nullable=False,
            server_default='true',
        )
    )


def downgrade():
    op.drop_column('users', 'notify_reservation_reminders')
