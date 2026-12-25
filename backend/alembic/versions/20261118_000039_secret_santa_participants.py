"""Secret Santa participants

Revision ID: 20261118_000039
Revises: 20261023_000038
Create Date: 2026-11-18
"""
from alembic import op
import sqlalchemy as sa

from app.services.santa_backfill import backfill_participants

revision = '20261118_000039'
down_revision = '20261023_000038'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('secret_santa_events', sa.Column('join_token', sa.String(32), nullable=True))
    op.add_column('secret_santa_events', sa.Column('join_enabled', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('secret_santa_events', sa.Column('exchange_date', sa.DateTime(timezone=True), nullable=True))
    op.add_column('secret_santa_events', sa.Column('description', sa.Text(), nullable=True))

    op.create_table(
        'secret_santa_participants',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('secret_santa_events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('source', sa.String(16), nullable=False),
        sa.Column('display_name', sa.String(100), nullable=False),
        sa.Column('name_key', sa.String(100), nullable=False),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('email_nudges', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('token_hash', sa.String(64), nullable=True),
        sa.Column('pin_hash', sa.String(255), nullable=True),
        sa.Column('pin_failed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('pin_locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(16), nullable=False, server_default='in'),
        sa.Column('about_likes', sa.Text(), nullable=True),
        sa.Column('about_dislikes', sa.Text(), nullable=True),
        sa.Column('about_notes', sa.Text(), nullable=True),
        sa.Column('wishlist_id', sa.Integer(), sa.ForeignKey('wishlists.id', ondelete='SET NULL'), nullable=True),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revealed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('link_saved_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_secret_santa_participants_id', 'secret_santa_participants', ['id'])

    op.add_column('secret_santa_assignments', sa.Column('giver_participant_id', sa.Integer(), sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'), nullable=True))
    op.add_column('secret_santa_assignments', sa.Column('receiver_participant_id', sa.Integer(), sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'), nullable=True))
    op.add_column('secret_santa_assignments', sa.Column('purchased_at', sa.DateTime(timezone=True), nullable=True))
    op.alter_column('secret_santa_assignments', 'giver_id', existing_type=sa.Integer(), nullable=True)
    op.alter_column('secret_santa_assignments', 'receiver_id', existing_type=sa.Integer(), nullable=True)

    op.add_column('secret_santa_exclusions', sa.Column('participant_a_id', sa.Integer(), sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'), nullable=True))
    op.add_column('secret_santa_exclusions', sa.Column('participant_b_id', sa.Integer(), sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'), nullable=True))
    op.alter_column('secret_santa_exclusions', 'user_a_id', existing_type=sa.Integer(), nullable=True)
    op.alter_column('secret_santa_exclusions', 'user_b_id', existing_type=sa.Integer(), nullable=True)

    op.add_column('guest_wishlist_shares', sa.Column('secret_santa_participant_id', sa.Integer(), sa.ForeignKey('secret_santa_participants.id', ondelete='CASCADE'), nullable=True))

    backfill_participants(op.get_bind())

    op.create_index('ix_secret_santa_events_join_token', 'secret_santa_events', ['join_token'], unique=True)
    op.create_index('ix_secret_santa_participants_token_hash', 'secret_santa_participants', ['token_hash'], unique=True)
    op.create_unique_constraint('uq_ss_participant_name', 'secret_santa_participants', ['event_id', 'name_key'])
    op.create_unique_constraint('uq_ss_assignment_giver_participant', 'secret_santa_assignments', ['event_id', 'giver_participant_id'])


def downgrade() -> None:
    op.drop_constraint('uq_ss_assignment_giver_participant', 'secret_santa_assignments', type_='unique')
    op.drop_column('guest_wishlist_shares', 'secret_santa_participant_id')
    op.drop_column('secret_santa_exclusions', 'participant_b_id')
    op.drop_column('secret_santa_exclusions', 'participant_a_id')
    op.drop_column('secret_santa_assignments', 'purchased_at')
    op.drop_column('secret_santa_assignments', 'receiver_participant_id')
    op.drop_column('secret_santa_assignments', 'giver_participant_id')
    op.drop_table('secret_santa_participants')
    op.drop_index('ix_secret_santa_events_join_token', table_name='secret_santa_events')
    op.drop_column('secret_santa_events', 'description')
    op.drop_column('secret_santa_events', 'exchange_date')
    op.drop_column('secret_santa_events', 'join_enabled')
    op.drop_column('secret_santa_events', 'join_token')
