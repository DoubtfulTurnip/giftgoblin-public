"""Add bug_reports table.

Revision ID: 20260326_000011
Revises: 20260326_000010
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000011'
down_revision = '20260326_000010'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bug_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('report_type', sa.String(20), nullable=False, server_default='bug'),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('username', sa.String(100), nullable=True),
        sa.Column('page_url', sa.String(2048), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table('bug_reports')
