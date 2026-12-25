"""Remember when a giftee's Santa was last told their About me changed

Revision ID: 20261120_000047
Revises: 20261120_000046
Create Date: 2026-11-20
"""
from alembic import op
import sqlalchemy as sa

revision = '20261120_000047'
down_revision = '20261120_000046'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'secret_santa_participants',
        sa.Column('about_notified_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('secret_santa_participants', 'about_notified_at')
