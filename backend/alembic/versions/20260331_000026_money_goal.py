"""Add money_goal item type and money_contributions table

Revision ID: 20260331_000026
Revises: 20260330_000025
Create Date: 2026-03-31
"""
from alembic import op
import sqlalchemy as sa

revision = '20260331_000026'
down_revision = '20260330_000025'
branch_labels = None
depends_on = None


def upgrade():
    # Add item_type and goal_amount columns to items table
    op.add_column('items', sa.Column('item_type', sa.String(), nullable=False, server_default='regular'))
    op.add_column('items', sa.Column('goal_amount', sa.Float(), nullable=True))

    # Create money_contributions table
    op.create_table(
        'money_contributions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('item_id', sa.Integer(), sa.ForeignKey('items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('guest_session_token', sa.String(64), nullable=True),
        sa.Column('guest_name', sa.String(100), nullable=True),
        sa.Column('amount', sa.Float(), nullable=False),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('is_anonymous', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('contributed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_money_contributions_item_id', 'money_contributions', ['item_id'])


def downgrade():
    op.drop_index('ix_money_contributions_item_id', table_name='money_contributions')
    op.drop_table('money_contributions')
    op.drop_column('items', 'goal_amount')
    op.drop_column('items', 'item_type')
