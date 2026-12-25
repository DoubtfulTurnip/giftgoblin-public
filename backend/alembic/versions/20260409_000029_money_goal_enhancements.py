"""money goal enhancements: contribution_end_date, cap_at_goal

Revision ID: 20260409_000029
Revises: 20260408_000028
Create Date: 2026-04-09

Changes:
- Add contribution_end_date to items (optional deadline; after which contributions close
  and progress is automatically revealed to the owner)
- Add cap_at_goal to items (optional flag to prevent contributions exceeding goal_amount)
"""
from alembic import op
import sqlalchemy as sa

revision = '20260409_000029'
down_revision = '20260408_000028'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('items', sa.Column(
        'contribution_end_date',
        sa.DateTime(timezone=True),
        nullable=True,
    ))
    op.add_column('items', sa.Column(
        'cap_at_goal',
        sa.Boolean(),
        nullable=False,
        server_default='false',
    ))


def downgrade():
    op.drop_column('items', 'cap_at_goal')
    op.drop_column('items', 'contribution_end_date')
