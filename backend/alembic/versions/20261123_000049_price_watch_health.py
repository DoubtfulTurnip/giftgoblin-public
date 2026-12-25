"""Price watch health tracking

Revision ID: 20261123_000049
Revises: 20261123_000048
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa

revision = '20261123_000049'
down_revision = '20261123_000048'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('items', sa.Column('price_fail_count', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('items', sa.Column('price_fail_reason', sa.String(length=32), nullable=True))
    op.add_column('items', sa.Column('price_fail_since', sa.DateTime(timezone=True), nullable=True))
    op.add_column('items', sa.Column('price_warned_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('items', sa.Column('price_paused_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('app_settings', sa.Column('price_warn_after', sa.Integer(), nullable=False, server_default='3'))
    op.add_column('app_settings', sa.Column('price_pause_after', sa.Integer(), nullable=False, server_default='7'))


def downgrade() -> None:
    op.drop_column('app_settings', 'price_pause_after')
    op.drop_column('app_settings', 'price_warn_after')
    op.drop_column('items', 'price_paused_at')
    op.drop_column('items', 'price_warned_at')
    op.drop_column('items', 'price_fail_since')
    op.drop_column('items', 'price_fail_reason')
    op.drop_column('items', 'price_fail_count')
