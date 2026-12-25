"""Add group_invites table for invite-based membership

Revision ID: 20260330_000022
Revises: 20260330_000021
Create Date: 2026-03-30

"""
from alembic import op
import sqlalchemy as sa


revision = '20260330_000022'
down_revision = '20260330_000021'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'group_invites',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('invited_user_id', sa.Integer(), nullable=False),
        sa.Column('invited_by_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(16), nullable=False, server_default='pending'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invited_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invited_by_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('group_id', 'invited_user_id', name='uq_group_invite_pending'),
    )
    op.create_index(op.f('ix_group_invites_id'), 'group_invites', ['id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_group_invites_id'), table_name='group_invites')
    op.drop_table('group_invites')
