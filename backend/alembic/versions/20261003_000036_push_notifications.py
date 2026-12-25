"""Push notification device tokens and the Firebase service account setting

Revision ID: 20261003_000036
Revises: 20261003_000035
Create Date: 2026-10-03
"""
from alembic import op
import sqlalchemy as sa

revision = '20261003_000036'
down_revision = '20261003_000035'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('app_settings', sa.Column('fcm_service_account', sa.String(), nullable=True))
    op.create_table(
        'device_tokens',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token', sa.String(length=512), nullable=False),
        sa.Column('platform', sa.String(length=20), nullable=False, server_default='android'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('token', name='uq_device_tokens_token'),
    )
    op.create_index('ix_device_tokens_id', 'device_tokens', ['id'])
    op.create_index('ix_device_tokens_user_id', 'device_tokens', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_device_tokens_user_id', table_name='device_tokens')
    op.drop_index('ix_device_tokens_id', table_name='device_tokens')
    op.drop_table('device_tokens')
    op.drop_column('app_settings', 'fcm_service_account')
