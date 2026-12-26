from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List, Optional


class Settings(BaseSettings):
    # Application
    PROJECT_NAME: str = "GiftGoblin"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api"
    
    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    
    # Database
    DATABASE_URL: str
    
    # Redis
    REDIS_URL: str
    
    # OAuth/OIDC (all optional)
    # Explicit, temporary migration for trusted verified-email IdPs only.
    OAUTH_ALLOW_VERIFIED_EMAIL_LINKING: bool = False
    OAUTH_CLIENT_ID: Optional[str] = ""
    OAUTH_CLIENT_SECRET: Optional[str] = ""
    OAUTH_REDIRECT_URI: Optional[str] = ""
    OAUTH_APP_REDIRECT_URI: Optional[str] = ""
    OAUTH_AUTHORIZE_URL: Optional[str] = ""
    OAUTH_TOKEN_URL: Optional[str] = ""
    OAUTH_USERINFO_URL: Optional[str] = ""
    OAUTH_END_SESSION_URL: Optional[str] = ""
    
    # SMTP (all optional)
    SMTP_HOST: Optional[str] = ""
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = ""
    SMTP_PASSWORD: Optional[str] = ""
    SMTP_FROM_EMAIL: Optional[str] = ""
    
    # Push notifications (optional)
    FCM_SERVICE_ACCOUNT_JSON: Optional[str] = ""

    # Frontend
    FRONTEND_URL: str = "http://localhost:8080"
    
    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:8080", "http://localhost:3000", "https://localhost"]
    
    # Admin
    ADMIN_EMAIL: str = ""  # Optional: Set first admin email
    
    @field_validator("SMTP_PORT", mode="before")
    @classmethod
    def _blank_smtp_port_uses_default(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return 587
        return value

    @property
    def oauth_enabled(self) -> bool:
        """Check if OAuth is configured."""
        return bool(self.OAUTH_CLIENT_ID and self.OAUTH_CLIENT_SECRET)
    
    @property
    def smtp_enabled(self) -> bool:
        """Check if SMTP is configured."""
        return bool(self.SMTP_HOST and self.SMTP_USER)
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
