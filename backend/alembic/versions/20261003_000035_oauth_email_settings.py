"""OAuth and email settings configurable from the admin panel

Revision ID: 20261003_000035
Revises: 20260925_000034
Create Date: 2026-10-03
"""
from alembic import op
import sqlalchemy as sa

revision = '20261003_000035'
down_revision = '20260925_000034'
branch_labels = None
depends_on = None

COLUMNS = (
    'oauth_client_id',
    'oauth_client_secret',
    'oauth_authorize_url',
    'oauth_token_url',
    'oauth_userinfo_url',
    'oauth_end_session_url',
    'oauth_redirect_uri',
    'oauth_app_redirect_uri',
    'smtp_host',
    'smtp_port',
    'smtp_user',
    'smtp_password',
    'smtp_from_email',
)


def upgrade():
    for name in COLUMNS:
        op.add_column('app_settings', sa.Column(name, sa.String(), nullable=True))


def downgrade():
    for name in reversed(COLUMNS):
        op.drop_column('app_settings', name)
