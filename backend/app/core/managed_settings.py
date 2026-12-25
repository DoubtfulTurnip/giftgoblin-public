import json
import os
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.app_settings import get_or_create_app_settings
from app.core.config import settings
from app.core.secret_store import decrypt_secret, encrypt_secret

OAUTH_SETTINGS = (
    {
        "key": "oauth_client_id",
        "env_var": "OAUTH_CLIENT_ID",
        "label": "Client ID",
        "help": "The client ID from your identity provider.",
        "kind": "text",
    },
    {
        "key": "oauth_client_secret",
        "env_var": "OAUTH_CLIENT_SECRET",
        "label": "Client secret",
        "help": "The client secret from your identity provider. Stored encrypted.",
        "kind": "text",
        "secret": True,
    },
    {
        "key": "oauth_authorize_url",
        "env_var": "OAUTH_AUTHORIZE_URL",
        "label": "Authorize URL",
        "help": "Your provider's authorization endpoint.",
        "kind": "url",
    },
    {
        "key": "oauth_token_url",
        "env_var": "OAUTH_TOKEN_URL",
        "label": "Token URL",
        "help": "Your provider's token endpoint.",
        "kind": "url",
    },
    {
        "key": "oauth_userinfo_url",
        "env_var": "OAUTH_USERINFO_URL",
        "label": "User info URL",
        "help": "Your provider's userinfo endpoint.",
        "kind": "url",
    },
    {
        "key": "oauth_end_session_url",
        "env_var": "OAUTH_END_SESSION_URL",
        "label": "End session URL (optional)",
        "help": "Where users are sent to end their provider session when they sign out.",
        "kind": "url",
    },
    {
        "key": "oauth_redirect_uri",
        "env_var": "OAUTH_REDIRECT_URI",
        "label": "Redirect URI",
        "help": "Where the provider returns after sign-in. Normally your site address followed by /oauth/callback.",
        "kind": "url",
    },
    {
        "key": "oauth_app_redirect_uri",
        "env_var": "OAUTH_APP_REDIRECT_URI",
        "label": "Android app redirect URI (optional)",
        "help": "Where the provider returns for the Android app, giftgoblin://oauth/callback. Register the same value with your provider.",
        "kind": "uri",
    },
)

EMAIL_SETTINGS = (
    {
        "key": "smtp_host",
        "env_var": "SMTP_HOST",
        "label": "SMTP host",
        "help": "Your mail server. Leave empty to turn email off.",
        "kind": "text",
    },
    {
        "key": "smtp_port",
        "env_var": "SMTP_PORT",
        "label": "SMTP port",
        "help": "Usually 587 (STARTTLS) or 465 (SSL). Defaults to 587.",
        "kind": "port",
    },
    {
        "key": "smtp_user",
        "env_var": "SMTP_USER",
        "label": "SMTP username",
        "help": "The account used to sign in. Leave empty if your mail server does not need a login.",
        "kind": "text",
    },
    {
        "key": "smtp_password",
        "env_var": "SMTP_PASSWORD",
        "label": "SMTP password",
        "help": "The password or app password for that account. Stored encrypted.",
        "kind": "text",
        "secret": True,
    },
    {
        "key": "smtp_from_email",
        "env_var": "SMTP_FROM_EMAIL",
        "label": "From address",
        "help": "The sender address shown on emails.",
        "kind": "email",
    },
)

PUSH_SETTINGS = (
    {
        "key": "fcm_service_account",
        "env_var": "FCM_SERVICE_ACCOUNT_JSON",
        "label": "Firebase service account key (JSON)",
        "help": "The private key file from Firebase project settings, Service accounts. Paste the whole file. Stored encrypted.",
        "kind": "json",
        "secret": True,
    },
)

MANAGED_GROUPS = {"oauth": OAUTH_SETTINGS, "email": EMAIL_SETTINGS, "push": PUSH_SETTINGS}

DEFAULT_SMTP_PORT = 587

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://\S+$")


def _env_value(entry: dict) -> str:
    env_var = entry["env_var"]
    if entry["kind"] == "port":
        return os.environ.get(env_var, "").strip()
    return str(getattr(settings, env_var, "") or "").strip()


def _stored_value(app_settings, entry: dict) -> str:
    raw = getattr(app_settings, entry["key"], None)
    if entry.get("secret"):
        return decrypt_secret(raw) or ""
    return (raw or "").strip()


def resolve_value(app_settings, entry: dict) -> str:
    return _env_value(entry) or _stored_value(app_settings, entry)


def _entries(group: str) -> tuple:
    return MANAGED_GROUPS[group]


def serialize_managed_settings(db: Session, group: str) -> list:
    app_settings = get_or_create_app_settings(db)
    result = []
    for entry in _entries(group):
        secret = bool(entry.get("secret"))
        env_value = _env_value(entry)
        locked = bool(env_value)
        stored = _stored_value(app_settings, entry)
        result.append({
            "key": entry["key"],
            "env_var": entry["env_var"],
            "label": entry["label"],
            "help": entry["help"],
            "kind": entry["kind"],
            "secret": secret,
            "locked": locked,
            "is_set": bool(env_value or stored),
            "env_value": None if secret else (env_value if locked else None),
            "admin_value": "" if secret else stored,
            "effective_value": None if secret else (env_value or stored or None),
        })
    return result


def parse_service_account(value: str) -> dict:
    try:
        info = json.loads(value)
    except ValueError:
        raise ValueError("Paste the whole service account JSON file")
    if not isinstance(info, dict) or info.get("type") != "service_account" or not info.get("project_id") \
            or not info.get("private_key") or not info.get("client_email"):
        raise ValueError("That is not a Firebase service account key file")
    return info


def validate_managed_value(entry: dict, value: str) -> None:
    kind = entry["kind"]
    label = entry["label"]
    if kind == "json":
        parse_service_account(value)
    if kind == "url" and not re.match(r"^https?://\S+$", value):
        raise ValueError(f"{label} must start with http:// or https://")
    if kind == "uri" and not _URI_RE.match(value):
        raise ValueError(f"{label} must look like scheme://path, for example giftgoblin://oauth/callback")
    if kind == "email" and not _EMAIL_RE.match(value):
        raise ValueError(f"{label} must be a valid email address")
    if kind == "port":
        if not value.isdigit() or not 1 <= int(value) <= 65535:
            raise ValueError(f"{label} must be a number between 1 and 65535")


def update_managed_settings(db: Session, group: str, form) -> list:
    app_settings = get_or_create_app_settings(db)
    changes = {}
    for entry in _entries(group):
        if _env_value(entry):
            continue
        key = entry["key"]
        secret = bool(entry.get("secret"))
        if secret and str(form.get(f"{key}__clear", "")).strip():
            changes[key] = None
            continue
        raw = form.get(key)
        value = (str(raw) if raw is not None else "").strip()
        if secret:
            if value:
                validate_managed_value(entry, value)
                changes[key] = encrypt_secret(value)
            continue
        if value:
            validate_managed_value(entry, value)
        changes[key] = value or None

    for key, value in changes.items():
        setattr(app_settings, key, value)
    db.add(app_settings)
    db.commit()
    return serialize_managed_settings(db, group)


@dataclass(frozen=True)
class OAuthConfig:
    client_id: str
    client_secret: str
    redirect_uri: str
    app_redirect_uri: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    end_session_url: str

    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.client_secret)


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    user: str
    password: str
    from_email: str

    @property
    def enabled(self) -> bool:
        return bool(self.host)


def _values(db: Session, group: str) -> dict:
    app_settings = get_or_create_app_settings(db)
    return {entry["key"]: resolve_value(app_settings, entry) for entry in _entries(group)}


def get_oauth_config(db: Session) -> OAuthConfig:
    v = _values(db, "oauth")
    return OAuthConfig(
        client_id=v["oauth_client_id"],
        client_secret=v["oauth_client_secret"],
        redirect_uri=v["oauth_redirect_uri"],
        app_redirect_uri=v["oauth_app_redirect_uri"],
        authorize_url=v["oauth_authorize_url"],
        token_url=v["oauth_token_url"],
        userinfo_url=v["oauth_userinfo_url"],
        end_session_url=v["oauth_end_session_url"],
    )


def get_smtp_config(db: Session) -> SmtpConfig:
    v = _values(db, "email")
    port = int(v["smtp_port"]) if v["smtp_port"].isdigit() else DEFAULT_SMTP_PORT
    return SmtpConfig(
        host=v["smtp_host"],
        port=port,
        user=v["smtp_user"],
        password=v["smtp_password"],
        from_email=v["smtp_from_email"],
    )


@dataclass(frozen=True)
class PushConfig:
    service_account_json: str

    @property
    def enabled(self) -> bool:
        return bool(self.service_account_json)


def get_push_config(db: Session) -> PushConfig:
    v = _values(db, "push")
    return PushConfig(service_account_json=v["fcm_service_account"])
