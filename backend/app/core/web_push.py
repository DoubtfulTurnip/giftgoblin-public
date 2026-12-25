import base64
import json
import logging
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.app_settings import get_or_create_app_settings
from app.core.config import settings
from app.core.push import PushResult
from app.core.secret_store import decrypt_secret, encrypt_secret
from app.models.web_push_subscription import WebPushSubscription

logger = logging.getLogger(__name__)

ALLOWED_PUSH_HOST_SUFFIXES = (
    ".googleapis.com",
    ".push.services.mozilla.com",
    ".notify.windows.com",
    ".push.apple.com",
)
MAX_BODY_LENGTH = 300
NO_BROWSERS_DETAIL = "No browsers registered for this user"


def is_allowed_endpoint(endpoint: str) -> bool:
    try:
        parsed = urlparse(endpoint)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.port not in (None, 443) or not host:
        return False
    return any(host.endswith(suffix) for suffix in ALLOWED_PUSH_HOST_SUFFIXES)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _generate_keys() -> tuple:
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid

    vapid = Vapid()
    vapid.generate_keys()
    private_pem = vapid.private_pem().decode()
    public = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return private_pem, _b64url(public)


def get_public_key(db: Session) -> str:
    app_settings = get_or_create_app_settings(db)
    if not app_settings.vapid_public_key or not decrypt_secret(app_settings.vapid_private_key):
        private_pem, public_key = _generate_keys()
        app_settings.vapid_private_key = encrypt_secret(private_pem)
        app_settings.vapid_public_key = public_key
        db.add(app_settings)
        db.commit()
    return app_settings.vapid_public_key


def _vapid_claims() -> dict:
    subject = f"mailto:{settings.ADMIN_EMAIL}" if settings.ADMIN_EMAIL else settings.FRONTEND_URL
    return {"sub": subject}


def send_web_push_to_user(
    db: Session, user_id: int, title: str, body: str = "", url: str = "/", endpoint: str | None = None
) -> PushResult:
    query = db.query(WebPushSubscription).filter(WebPushSubscription.user_id == user_id)
    if endpoint:
        query = query.filter(WebPushSubscription.endpoint == endpoint)
    subscriptions = query.all()
    if not subscriptions:
        return PushResult(detail=NO_BROWSERS_DETAIL)

    app_settings = get_or_create_app_settings(db)
    private_pem = decrypt_secret(app_settings.vapid_private_key)
    if not private_pem:
        return PushResult(detail="Web push has not been set up yet")

    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    vapid = Vapid.from_pem(private_pem.encode())
    payload = json.dumps({"title": title[:100], "body": (body or "")[:MAX_BODY_LENGTH], "url": url})
    result = PushResult()
    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=vapid,
                vapid_claims=_vapid_claims(),
                ttl=86400,
                timeout=10,
            )
            result.sent += 1
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                db.delete(subscription)
                result.removed += 1
            else:
                result.failed += 1
                result.detail = str(exc)[:200]
        except Exception as exc:
            result.failed += 1
            result.detail = str(exc)[:200]
    if result.removed:
        db.commit()
    if not result.detail:
        result.detail = f"Sent to {result.sent} browser(s)" if result.sent else "No active browsers"
    return result

