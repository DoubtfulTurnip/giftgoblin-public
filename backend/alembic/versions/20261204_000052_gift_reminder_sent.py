"""Remember when an organiser last sent the gift reminder

Revision ID: 20261204_000052
Revises: 20261126_000051
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = '20261204_000052'
down_revision = '20261126_000051'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'secret_santa_events',
        sa.Column('gift_reminder_sent_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('secret_santa_events', 'gift_reminder_sent_at')
