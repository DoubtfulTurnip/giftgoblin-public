from sqlalchemy import Boolean, Column, Integer, String, DateTime
from sqlalchemy.sql import func

from app.core.database import Base


class AppSettings(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, default=1)
    local_login_enabled = Column(Boolean, nullable=False, default=True)
    oauth_login_enabled = Column(Boolean, nullable=False, default=False)
    oauth_provider_name = Column(String, nullable=False, default="SSO")
    allow_public_registration = Column(Boolean, nullable=False, default=True)
    backup_schedule = Column(String(20), nullable=False, default="disabled", server_default="'disabled'")
    byparr_url = Column(String, nullable=True)
    browserless_url = Column(String, nullable=True)
    browserless_token = Column(String, nullable=True)
    firecrawl_url = Column(String, nullable=True)
    firecrawl_api_key = Column(String, nullable=True)
    browserless_cloud_url = Column(String, nullable=True)
    browserless_cloud_token = Column(String, nullable=True)
    browserless_cloud_proxy = Column(String, nullable=True)
    browserless_cloud_proxy_country = Column(String, nullable=True)
    browserless_cloud_mode = Column(String, nullable=True)
    browserless_cloud_monthly_limit = Column(String, nullable=True)
    fetch_tier_order = Column(String, nullable=True)
    price_warn_after = Column(Integer, nullable=False, default=3, server_default="3")
    price_pause_after = Column(Integer, nullable=False, default=7, server_default="7")
    oauth_client_id = Column(String, nullable=True)
    oauth_client_secret = Column(String, nullable=True)
    oauth_authorize_url = Column(String, nullable=True)
    oauth_token_url = Column(String, nullable=True)
    oauth_userinfo_url = Column(String, nullable=True)
    oauth_end_session_url = Column(String, nullable=True)
    oauth_redirect_uri = Column(String, nullable=True)
    oauth_app_redirect_uri = Column(String, nullable=True)
    smtp_host = Column(String, nullable=True)
    smtp_port = Column(String, nullable=True)
    smtp_user = Column(String, nullable=True)
    smtp_password = Column(String, nullable=True)
    smtp_from_email = Column(String, nullable=True)
    fcm_service_account = Column(String, nullable=True)
    vapid_private_key = Column(String, nullable=True)
    vapid_public_key = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
