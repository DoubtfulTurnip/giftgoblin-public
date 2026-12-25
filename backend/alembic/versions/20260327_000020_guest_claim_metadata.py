"""Add ip_address, user_agent and management_link_saved_at to guest_claims

Revision ID: 20260327_000020
Revises: 20260327_000019
Create Date: 2026-03-27

"""
from alembic import op
import sqlalchemy as sa

revision = '20260327_000020'
down_revision = '20260327_000019'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('guest_claims', sa.Column('ip_address', sa.String(45), nullable=True))
    op.add_column('guest_claims', sa.Column('user_agent', sa.String(512), nullable=True))
    op.add_column('guest_claims', sa.Column('management_link_saved_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('guest_claims', 'management_link_saved_at')
    op.drop_column('guest_claims', 'user_agent')
    op.drop_column('guest_claims', 'ip_address')
