"""In-app notification endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.push import NO_DEVICES_DETAIL, NOT_CONFIGURED_DETAIL, send_to_user
from app.core.security import get_current_user
from app.core.web_push import NO_BROWSERS_DETAIL, get_public_key, is_allowed_endpoint, send_web_push_to_user
from app.models.device_token import DeviceToken
from app.models.notification import Notification
from app.models.web_push_subscription import WebPushSubscription
from app.models.user import User

router = APIRouter()


class DeviceRegistration(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    platform: str = Field(default="android", max_length=20)


class WebPushKeys(BaseModel):
    p256dh: str = Field(min_length=10, max_length=255)
    auth: str = Field(min_length=10, max_length=255)


class WebPushRegistration(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)
    keys: WebPushKeys


class WebPushRemoval(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)


@router.get("/notifications/web-push/key")
def web_push_public_key(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the public VAPID key the browser needs to subscribe, creating the key pair on first use."""
    return {"public_key": get_public_key(db)}


@router.post("/notifications/web-push/subscription")
def register_web_push(
    data: WebPushRegistration,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Save this browser's push subscription, moving it to the current user if needed."""
    if not is_allowed_endpoint(data.endpoint):
        raise HTTPException(status_code=400, detail="Unsupported push service")
    subscription = db.query(WebPushSubscription).filter(WebPushSubscription.endpoint == data.endpoint).first()
    if subscription:
        subscription.user_id = current_user.id
        subscription.p256dh = data.keys.p256dh
        subscription.auth = data.keys.auth
    else:
        db.add(WebPushSubscription(
            user_id=current_user.id,
            endpoint=data.endpoint,
            p256dh=data.keys.p256dh,
            auth=data.keys.auth,
        ))
    db.commit()
    return {"message": "Browser registered"}


@router.delete("/notifications/web-push/subscription")
def unregister_web_push(
    data: WebPushRemoval,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop sending push notifications to this browser."""
    db.query(WebPushSubscription).filter(
        WebPushSubscription.endpoint == data.endpoint,
        WebPushSubscription.user_id == current_user.id,
    ).delete()
    db.commit()
    return {"message": "Browser removed"}


TEST_TITLE = "GiftGoblin test notification"
TEST_BODY = "Push notifications are working."


class BrowserTest(BaseModel):
    endpoint: str | None = Field(default=None, max_length=2048)


@router.post("/notifications/test/phone")
@limiter.limit("5/minute")
def test_phone_notification(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Send a test notification to the current user's Android phones through Firebase."""
    result = send_to_user(db, current_user.id, TEST_TITLE, TEST_BODY)
    if result.ok:
        return {"ok": True, "detail": f"Test notification sent to {result.sent} phone(s)"}
    if result.detail == NO_DEVICES_DETAIL:
        return {"ok": False, "detail": "No phone is registered for your account yet. Check the status above."}
    if result.detail == NOT_CONFIGURED_DETAIL:
        return {"ok": False, "detail": "Phone push is not set up on this server yet. Ask an admin to add the Firebase key."}
    return {"ok": False, "detail": result.detail}


@router.post("/notifications/test/browser")
@limiter.limit("5/minute")
def test_browser_notification(
    request: Request,
    data: BrowserTest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Send a test notification to this browser, or to all of the user's browsers if no endpoint is given."""
    result = send_web_push_to_user(db, current_user.id, TEST_TITLE, TEST_BODY, endpoint=data.endpoint)
    if result.ok:
        return {"ok": True, "detail": "Test notification sent to this browser" if data.endpoint else f"Test notification sent to {result.sent} browser(s)"}
    if result.detail == NO_BROWSERS_DETAIL:
        return {"ok": False, "detail": "Browser notifications are not turned on for this browser yet."}
    return {"ok": False, "detail": result.detail}


@router.post("/notifications/devices")
def register_device(
    data: DeviceRegistration,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Register this device for push notifications, moving it to the current user if needed."""
    device = db.query(DeviceToken).filter(DeviceToken.token == data.token).first()
    if device:
        device.user_id = current_user.id
        device.platform = data.platform
        device.last_seen_at = func.now()
    else:
        db.add(DeviceToken(user_id=current_user.id, token=data.token, platform=data.platform))
    db.commit()
    return {"message": "Device registered"}


@router.delete("/notifications/devices")
def unregister_device(
    data: DeviceRegistration,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop sending push notifications to this device, for example when signing out."""
    db.query(DeviceToken).filter(
        DeviceToken.token == data.token,
        DeviceToken.user_id == current_user.id,
    ).delete()
    db.commit()
    return {"message": "Device removed"}


@router.get("/notifications")
def list_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current user's notifications, newest first (max 50)."""
    notifs = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "body": n.body,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in notifs
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a single notification as read."""
    notif = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"message": "Marked as read"}


@router.post("/notifications/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark all of the current user's notifications as read."""
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,  # noqa: E712
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read"}


@router.delete("/notifications/{notification_id}")
def dismiss_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Permanently dismiss (delete) a single notification."""
    notif = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.delete(notif)
    db.commit()
    return {"message": "Dismissed"}


@router.delete("/notifications")
def dismiss_all_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Permanently dismiss all of the current user's notifications."""
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
    ).delete()
    db.commit()
    return {"message": "All dismissed"}
