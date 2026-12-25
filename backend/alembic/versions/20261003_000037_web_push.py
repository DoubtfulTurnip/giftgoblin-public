"""Web push subscriptions and the generated VAPID keys

Revision ID: 20261003_000037
Revises: 20261003_000036
Create Date: 2026-10-03
"""
from alembic import op
import sqlalchemy as sa

revision = '20261003_000037'
down_revision = '20261003_000036'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('app_settings', sa.Column('vapid_private_key', sa.String(), nullable=True))
    op.add_column('app_settings', sa.Column('vapid_public_key', sa.String(), nullable=True))
    op.create_table(
        'web_push_subscriptions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('endpoint', sa.String(length=2048), nullable=False),
        sa.Column('p256dh', sa.String(length=255), nullable=False),
        sa.Column('auth', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('endpoint', name='uq_web_push_subscriptions_endpoint'),
    )
    op.create_index('ix_web_push_subscriptions_id', 'web_push_subscriptions', ['id'])
    op.create_index('ix_web_push_subscriptions_user_id', 'web_push_subscriptions', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_web_push_subscriptions_user_id', table_name='web_push_subscriptions')
    op.drop_index('ix_web_push_subscriptions_id', table_name='web_push_subscriptions')
    op.drop_table('web_push_subscriptions')
    op.drop_column('app_settings', 'vapid_public_key')
    op.drop_column('app_settings', 'vapid_private_key')
