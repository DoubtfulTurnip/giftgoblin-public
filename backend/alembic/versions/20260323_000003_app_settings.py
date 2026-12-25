"""app settings

Revision ID: 20260323_000003
Revises: 20260320_000002
Create Date: 2026-03-23 11:15:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260323_000003"
down_revision = "20260320_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("local_login_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("oauth_login_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("oauth_provider_name", sa.String(), nullable=False, server_default="SSO"),
        sa.Column("allow_public_registration", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.execute(
        sa.text(
            """
            INSERT INTO app_settings (
                id,
                local_login_enabled,
                oauth_login_enabled,
                oauth_provider_name,
                allow_public_registration
            ) VALUES (1, true, false, 'SSO', true)
            """
        )
    )


def downgrade() -> None:
    op.drop_table("app_settings")
