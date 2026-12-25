"""Add preferred_theme to users and group_shares table

Revision ID: 20260327_000017
Revises: 20260327_000016
Create Date: 2026-03-27
"""
from alembic import op
import sqlalchemy as sa

revision = '20260327_000017'
down_revision = '20260327_000016'
branch_labels = None
depends_on = None


def upgrade():
    # Add preferred_theme column to users
    op.add_column(
        'users',
        sa.Column('preferred_theme', sa.String(length=10), nullable=True)
    )

    # Create group_shares table
    op.create_table(
        'group_shares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('wishlist_id', sa.Integer(), nullable=False),
        sa.Column('shared_by_id', sa.Integer(), nullable=False),
        sa.Column('can_edit', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['wishlist_id'], ['wishlists.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['shared_by_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('group_id', 'wishlist_id', name='uq_group_shares_group_wishlist'),
    )
    op.create_index('ix_group_shares_group_id', 'group_shares', ['group_id'])
    op.create_index('ix_group_shares_id', 'group_shares', ['id'])


def downgrade():
    op.drop_index('ix_group_shares_id', table_name='group_shares')
    op.drop_index('ix_group_shares_group_id', table_name='group_shares')
    op.drop_table('group_shares')
    op.drop_column('users', 'preferred_theme')
