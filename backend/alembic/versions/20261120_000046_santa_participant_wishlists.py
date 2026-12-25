"""Let a Secret Santa participant share several wishlists with their Santa

Revision ID: 20261120_000046
Revises: 20261120_000045
Create Date: 2026-11-20
"""
from alembic import op
import sqlalchemy as sa

revision = '20261120_000046'
down_revision = '20261120_000045'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'secret_santa_participant_wishlists',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column(
            'participant_id',
            sa.Integer(),
            sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column('wishlist_id', sa.Integer(), sa.ForeignKey('wishlists.id', ondelete='CASCADE'), nullable=False),
        sa.UniqueConstraint('participant_id', 'wishlist_id', name='uq_ss_participant_wishlist'),
    )
    op.create_index(
        'ix_secret_santa_participant_wishlists_participant_id',
        'secret_santa_participant_wishlists',
        ['participant_id'],
    )
    op.create_index(
        'ix_secret_santa_participant_wishlists_wishlist_id',
        'secret_santa_participant_wishlists',
        ['wishlist_id'],
    )
    op.execute(
        "INSERT INTO secret_santa_participant_wishlists (participant_id, wishlist_id) "
        "SELECT id, wishlist_id FROM secret_santa_participants WHERE wishlist_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_index('ix_secret_santa_participant_wishlists_wishlist_id', table_name='secret_santa_participant_wishlists')
    op.drop_index('ix_secret_santa_participant_wishlists_participant_id', table_name='secret_santa_participant_wishlists')
    op.drop_table('secret_santa_participant_wishlists')
