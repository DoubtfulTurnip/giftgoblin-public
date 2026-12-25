"""Add purchased flag to ss_assignments and secret_santa_opt_outs table

Revision ID: 20260330_000023
Revises: 20260330_000022
Create Date: 2026-03-30
"""
from alembic import op
import sqlalchemy as sa

revision = '20260330_000023'
down_revision = '20260330_000022'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('secret_santa_assignments',
        sa.Column('purchased', sa.Boolean(), nullable=False, server_default='false')
    )

    op.create_table(
        'secret_santa_opt_outs',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('secret_santa_events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.UniqueConstraint('event_id', 'user_id', name='uq_ss_opt_out'),
    )


def downgrade():
    op.drop_table('secret_santa_opt_outs')
    op.drop_column('secret_santa_assignments', 'purchased')
