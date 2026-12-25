import hashlib
import json
import logging
import threading
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.managed_settings import get_push_config
from app.models.device_token import DeviceToken

logger = logging.getLogger(__name__)

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM_URL = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
MAX_BODY_LENGTH = 300
NOT_CONFIGURED_DETAIL = "Push notifications are not configured"
NO_DEVICES_DETAIL = "No devices registered for this user"

_client_cache: dict = {}


@dataclass
class PushResult:
    sent: int = 0
    failed: int = 0
    removed: int = 0
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.sent > 0 and self.failed == 0


def _client(service_account_json: str):
    key = hashlib.sha256(service_account_json.encode()).hexdigest()
    cached = _client_cache.get(key)
    if cached:
        return cached
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    info = json.loads(service_account_json)
    credentials = service_account.Credentials.from_service_account_info(info, scopes=[FCM_SCOPE])
    entry = (AuthorizedSession(credentials), info["project_id"])
    _client_cache.clear()
    _client_cache[key] = entry
    return entry


def _send_one(session, project_id: str, token: str, title: str, body: str, link: str = "") -> tuple:
    message = {
        "token": token,
        "notification": {"title": title[:100], "body": (body or "")[:MAX_BODY_LENGTH]},
        "android": {"priority": "HIGH"},
    }
    if link:
        message["data"] = {"link": link}
    response = session.post(FCM_URL.format(project_id=project_id), json={"message": message}, timeout=10)
    if response.ok:
        return "ok", ""
    try:
        error = response.json().get("error", {})
    except ValueError:
        error = {}
    status = error.get("status", "")
    text = error.get("message") or f"HTTP {response.status_code}"
    if response.status_code == 404 or status in ("UNREGISTERED", "NOT_FOUND"):
        return "unregistered", text
    return "error", text


def send_to_user(db: Session, user_id: int, title: str, body: str = "", link: str = "") -> PushResult:
    config = get_push_config(db)
    if not config.enabled:
        return PushResult(detail=NOT_CONFIGURED_DETAIL)
    tokens = db.query(DeviceToken).filter(DeviceToken.user_id == user_id).all()
    if not tokens:
        return PushResult(detail=NO_DEVICES_DETAIL)
    try:
        session, project_id = _client(config.service_account_json)
    except Exception as exc:
        logger.warning("Could not load the Firebase service account: %s", exc)
        return PushResult(failed=len(tokens), detail="The Firebase service account key could not be loaded")

    result = PushResult()
    for device in tokens:
        try:
            outcome, text = _send_one(session, project_id, device.token, title, body, link)
        except Exception as exc:
            outcome, text = "error", str(exc)
        if outcome == "ok":
            result.sent += 1
        elif outcome == "unregistered":
            db.delete(device)
            result.removed += 1
        else:
            result.failed += 1
            result.detail = text
    if result.removed:
        db.commit()
    if not result.detail:
        result.detail = f"Sent to {result.sent} device(s)" if result.sent else "No active devices"
    return result


def _deliver(items: list) -> None:
    from app.core.database import SessionLocal
    from app.core.web_push import send_web_push_to_user

    db = SessionLocal()
    try:
        for user_id, title, body, *rest in items:
            link = rest[0] if rest else ""
            extra = {"link": link} if link else {}
            senders = (
                lambda: send_to_user(db, user_id, title, body, **extra),
                lambda: send_web_push_to_user(db, user_id, title, body, **({"url": link} if link else {})),
            )
            for send in senders:
                try:
                    send()
                except Exception as exc:
                    logger.warning("Push delivery failed for user %s: %s", user_id, exc)
                    db.rollback()
    except Exception as exc:
        logger.debug("Push delivery skipped: %s", exc)
    finally:
        db.close()


def deliver_async(items: list) -> None:
    if not items:
        return
    threading.Thread(target=_deliver, args=(items,), daemon=True).start()
