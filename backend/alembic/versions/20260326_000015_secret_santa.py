"""Add Secret Santa tables.

Revision ID: 20260326_000015
Revises: 20260326_000014
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000015'
down_revision = '20260326_000014'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'secret_santa_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('group_id', sa.Integer(), sa.ForeignKey('groups.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False, server_default='Secret Santa'),
        sa.Column('budget', sa.Float(), nullable=True),
        sa.Column('currency', sa.String(3), nullable=True, server_default='USD'),
        sa.Column('draw_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(16), nullable=False, server_default='pending'),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        'secret_santa_assignments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('secret_santa_events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('giver_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('receiver_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.UniqueConstraint('event_id', 'giver_id', name='uq_ss_assignment_giver'),
    )

    op.create_table(
        'secret_santa_exclusions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('secret_santa_events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_a_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_b_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
    )


def downgrade():
    op.drop_table('secret_santa_exclusions')
    op.drop_table('secret_santa_assignments')
    op.drop_table('secret_santa_events')
