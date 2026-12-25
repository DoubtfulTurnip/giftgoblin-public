"""Add bug_votes table for feature request voting

Revision ID: 20260327_000019
Revises: 20260327_000018
Create Date: 2026-03-27

"""
from alembic import op
import sqlalchemy as sa

revision = '20260327_000019'
down_revision = '20260327_000018'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bug_votes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('bug_report_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['bug_report_id'], ['bug_reports.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('bug_report_id', 'user_id', name='uq_bug_votes_report_user'),
    )
    op.create_index('ix_bug_votes_id', 'bug_votes', ['id'])
    op.create_index('ix_bug_votes_bug_report_id', 'bug_votes', ['bug_report_id'])


def downgrade():
    op.drop_index('ix_bug_votes_bug_report_id', table_name='bug_votes')
    op.drop_index('ix_bug_votes_id', table_name='bug_votes')
    op.drop_table('bug_votes')
