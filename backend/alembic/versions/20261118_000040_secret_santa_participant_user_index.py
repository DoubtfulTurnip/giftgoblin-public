"""Secret Santa participant unique user per event

Revision ID: 20261118_000040
Revises: 20261118_000039
Create Date: 2026-11-18
"""
from alembic import op
import sqlalchemy as sa

revision = '20261118_000040'
down_revision = '20261118_000039'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        'uq_ss_participant_event_user', 'secret_santa_participants', ['event_id', 'user_id'],
        unique=True, postgresql_where=sa.text('user_id IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('uq_ss_participant_event_user', table_name='secret_santa_participants')
