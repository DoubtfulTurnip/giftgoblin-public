"""Add permission_level to shared_lists

Revision ID: 20260408_000028
Revises: 20260404_000027
Create Date: 2026-04-08 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '20260408_000028'
down_revision = '20260404_000027'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'shared_lists',
        sa.Column('permission_level', sa.String(20), nullable=False, server_default='viewer')
    )
    # Migrate existing can_edit=True rows to 'editor'
    op.execute(
        "UPDATE shared_lists SET permission_level = 'editor' WHERE can_edit = TRUE"
    )


def downgrade():
    op.drop_column('shared_lists', 'permission_level')
