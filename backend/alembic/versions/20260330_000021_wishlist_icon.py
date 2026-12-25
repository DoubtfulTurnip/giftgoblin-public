"""Add icon column to wishlists

Revision ID: 20260330_000021
Revises: 20260327_000020
Create Date: 2026-03-30

"""
from alembic import op
import sqlalchemy as sa


revision = '20260330_000021'
down_revision = '20260327_000020'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'wishlists',
        sa.Column('icon', sa.String(10), nullable=False, server_default='📋')
    )


def downgrade():
    op.drop_column('wishlists', 'icon')
