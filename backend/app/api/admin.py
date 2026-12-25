import json
import logging
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.core import backup_store, database_recovery
from app.core.fetch_log import recent_activity
from app.core import price_health
from sqlalchemy.orm import Session

from pydantic import BaseModel

from app.core.app_settings import (
    DEFAULT_OAUTH_PROVIDER_NAME,
    FETCH_TIER_SETTINGS,
    FETCH_TIER_TEST_GROUPS,
    browserless_cloud_configured,
    get_browserless_cloud_limit,
    get_or_create_app_settings,
    resolve_fetch_tier_test_target,
    validate_fetch_setting_value,
    serialize_admin_auth_settings,
    serialize_fetch_settings,
    serialize_fetch_tier_order,
    set_fetch_tier_order,
)
from app.core.config import settings
from app.core.email_templates import test_email
from app.core.database import get_db
from app.core.fetch_tier_check import check_fetch_tier_connection
from app.core.mailer import send_email_detailed
from app.core.push import NO_DEVICES_DETAIL, send_to_user
from app.core.managed_settings import (
    get_oauth_config,
    get_push_config,
    get_smtp_config,
    serialize_managed_settings,
    update_managed_settings,
)
from app.core.limiter import limiter
from app.core.security import get_current_active_admin, get_current_user
from app.models.group import Group, GroupMember
from app.models.user import User
from app.models.wishlist import GuestWishlistShare, GuestClaim, Item, ItemWatch, ShareInvite, WishList

logger = logging.getLogger(__name__)

# Categories the worker writes to via _log_error() in worker/tasks.py.
WORKER_ERROR_CATEGORIES = ("fetch", "price_watch", "notification", "backup")

router = APIRouter()

@router.get("/settings/auth")
async def get_auth_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Return authentication settings (admin only)."""
    return serialize_admin_auth_settings(db)


@router.put("/settings/auth")
async def update_auth_settings(
    local_login_enabled: bool = Form(...),
    oauth_login_enabled: bool = Form(...),
    oauth_provider_name: str = Form(DEFAULT_OAUTH_PROVIDER_NAME),
    allow_public_registration: bool = Form(True),
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Update authentication settings (admin only)."""
    if not local_login_enabled and not oauth_login_enabled:
        raise HTTPException(status_code=400, detail="At least one sign-in method must remain enabled")

    if oauth_login_enabled and not get_oauth_config(db).enabled:
        raise HTTPException(status_code=400, detail="OAuth is not configured on the server")

    app_settings = get_or_create_app_settings(db)
    app_settings.local_login_enabled = local_login_enabled
    app_settings.oauth_login_enabled = oauth_login_enabled
    app_settings.oauth_provider_name = oauth_provider_name.strip() or DEFAULT_OAUTH_PROVIDER_NAME
    app_settings.allow_public_registration = allow_public_registration and local_login_enabled

    db.add(app_settings)
    db.commit()
    db.refresh(app_settings)

    return serialize_admin_auth_settings(db)


@router.get("/settings/fetch")
async def get_fetch_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Return fetch-tier service URLs and whether each is locked by an env var (admin only)."""
    return serialize_fetch_settings(db)


@router.get("/settings/fetch/status")
async def get_fetch_tier_status(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Live health of the metered fetch tier: paused after the account refused requests, or at its monthly limit."""
    from app.core import tier_health

    limit = get_browserless_cloud_limit(db)
    return {
        "browserless_cloud": {
            "configured": browserless_cloud_configured(db),
            **tier_health.status("browserless_cloud", limit),
        },
    }


@router.put("/settings/fetch")
async def update_fetch_settings(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Update admin-configured fetch-tier URLs (admin only). Rejects any field locked by an env var.

    Secret fields (API tokens/keys) are never echoed back to the client, so a blank submission
    for one leaves the stored value untouched instead of clearing it — only a non-blank value
    replaces it. A `{key}__clear=1` field explicitly clears a secret instead.
    """
    form = await request.form()

    for entry in FETCH_TIER_SETTINGS:
        if os.environ.get(entry["env_var"], "").strip():
            continue
        error = validate_fetch_setting_value(entry, str(form.get(entry["key"]) or "").strip())
        if error:
            raise HTTPException(status_code=400, detail=error)

    for entry in FETCH_TIER_SETTINGS:
        if os.environ.get(entry["env_var"], "").strip():
            continue  # env-locked fields are left untouched, not overwritten
        is_secret = bool(entry.get("secret"))
        if is_secret and str(form.get(f"{entry['key']}__clear", "")).strip():
            app_settings = get_or_create_app_settings(db)
            setattr(app_settings, entry["key"], None)
            db.add(app_settings)
            continue
        raw_value = form.get(entry["key"])
        value = (str(raw_value) if raw_value is not None else "").strip() or None
        if value is None and is_secret:
            continue  # blank means "no change" for secrets, since the real value is never sent to the client
        app_settings = get_or_create_app_settings(db)
        setattr(app_settings, entry["key"], value)
        db.add(app_settings)

    db.commit()

    return serialize_fetch_settings(db)


@router.get("/settings/fetch/order")
async def get_fetch_tier_order_endpoint(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Return the current fetch-tier escalation order and every valid tier (admin only)."""
    return serialize_fetch_tier_order(db)


class FetchTierOrderUpdate(BaseModel):
    order: list[str]


@router.put("/settings/fetch/order")
async def update_fetch_tier_order(
    body: FetchTierOrderUpdate,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Update the fetch-tier escalation order (admin only). Unknown keys are dropped and any
    missing known tier is appended, so the worker always has a complete order to run."""
    return set_fetch_tier_order(db, body.order)


class FetchTierTestRequest(BaseModel):
    group: str
    url: str
    secret: Optional[str] = None


@router.post("/settings/fetch/test")
@limiter.limit("10/minute")
async def test_fetch_tier(
    request: Request,
    body: FetchTierTestRequest,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Test connectivity to a fetch-tier service with the given (possibly unsaved) URL/secret (admin only)."""
    if body.group not in FETCH_TIER_TEST_GROUPS:
        raise HTTPException(status_code=400, detail=f"Unknown fetch tier: {body.group}")
    url, secret = resolve_fetch_tier_test_target(db, body.group, body.url, body.secret)
    return await check_fetch_tier_connection(body.group, url, secret)


async def _update_managed_group(request: Request, db: Session, group: str) -> list:
    form = await request.form()
    try:
        return update_managed_settings(db, group, form)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/settings/oauth")
async def get_oauth_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Return the OAuth connection settings and which are locked by an environment variable (admin only)."""
    return serialize_managed_settings(db, "oauth")


@router.put("/settings/oauth")
async def update_oauth_settings(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Update OAuth connection settings (admin only). Fields set by an environment variable are ignored."""
    return await _update_managed_group(request, db, "oauth")


@router.get("/settings/email")
async def get_email_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Return the email settings and which are locked by an environment variable (admin only)."""
    return serialize_managed_settings(db, "email")


@router.put("/settings/email")
async def update_email_settings(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Update email settings (admin only). Fields set by an environment variable are ignored."""
    return await _update_managed_group(request, db, "email")


@router.post("/settings/email/test")
@limiter.limit("5/minute")
async def send_test_email(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Send a test email to the signed-in admin using the saved email settings (admin only)."""
    config = get_smtp_config(db)
    if not config.enabled:
        return {"ok": False, "detail": "Email is not configured. Save an SMTP host first."}
    mail = test_email(
        host=config.host,
        port=config.port,
        from_address=config.from_email or config.user or "",
        to_address=current_admin.email,
        base_url=settings.FRONTEND_URL,
    )
    ok, detail = send_email_detailed(
        current_admin.email,
        mail.subject,
        mail.text,
        mail.html,
        config=config,
    )
    if ok:
        return {"ok": True, "detail": f"Test email sent to {current_admin.email}"}
    return {"ok": False, "detail": detail}


@router.get("/settings/push")
async def get_push_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Return the push notification settings and whether they are locked by an environment variable (admin only)."""
    return serialize_managed_settings(db, "push")


@router.put("/settings/push")
async def update_push_settings(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Update push notification settings (admin only). Fields set by an environment variable are ignored."""
    return await _update_managed_group(request, db, "push")


@router.post("/settings/push/test")
@limiter.limit("5/minute")
def send_test_push(
    request: Request,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Send a test push notification through Firebase to the signed-in admin's Android devices (admin only)."""
    if not get_push_config(db).enabled:
        return {"ok": False, "detail": "Push is not configured. Save the Firebase service account key first."}
    result = send_to_user(
        db,
        current_admin.id,
        "GiftGoblin test notification",
        "Push notifications are working on this device.",
    )
    if result.ok:
        return {"ok": True, "detail": f"Test notification sent to {result.sent} device(s)"}
    if result.detail == NO_DEVICES_DETAIL:
        return {"ok": False, "detail": "No Android devices registered yet. Open the Android app and sign in, then try again."}
    return {"ok": False, "detail": result.detail}


_BACKUP_SCHEDULES = ("disabled", "daily", "weekly", "monthly")


@router.get("/settings/backup-schedule")
async def get_backup_schedule(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Return backup schedule setting (admin only)."""
    app_settings = get_or_create_app_settings(db)
    return {"backup_schedule": app_settings.backup_schedule}


@router.put("/settings/backup-schedule")
async def update_backup_schedule(
    schedule: str = Form(...),
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Update backup schedule setting (admin only)."""
    if schedule not in _BACKUP_SCHEDULES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid schedule. Must be one of: {', '.join(_BACKUP_SCHEDULES)}"
        )
    app_settings = get_or_create_app_settings(db)
    app_settings.backup_schedule = schedule
    db.add(app_settings)
    db.commit()
    return {"backup_schedule": app_settings.backup_schedule}


class PriceWatchSettings(BaseModel):
    warn_after: int
    pause_after: int


def _price_watch_settings(db: Session) -> dict:
    row = get_or_create_app_settings(db)
    warn, pause = price_health.thresholds(row.price_warn_after, row.price_pause_after)
    return {"warn_after": warn, "pause_after": pause}


@router.get("/price-watch/settings")
async def get_price_watch_settings(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    return _price_watch_settings(db)


@router.put("/price-watch/settings")
async def update_price_watch_settings(
    body: PriceWatchSettings,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    if not 1 <= body.warn_after < body.pause_after <= price_health.MAX_THRESHOLD:
        raise HTTPException(
            status_code=400,
            detail=f"Use whole numbers from 1 to {price_health.MAX_THRESHOLD}, with the warning set lower than the pause.",
        )
    row = get_or_create_app_settings(db)
    row.price_warn_after = body.warn_after
    row.price_pause_after = body.pause_after
    db.add(row)
    db.commit()
    return _price_watch_settings(db)


@router.get("/price-watch")
async def list_price_watch(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    items = db.query(Item).filter(Item.price_paused_at.isnot(None) | Item.price_warned_at.isnot(None)).all()
    owners = {}
    if items:
        owners = {u.id: u for u in db.query(User).filter(User.id.in_({i.owner_id for i in items})).all()}
    rows = []
    for item in items:
        owner = owners.get(item.owner_id)
        rows.append({
            "id": item.id,
            "title": item.title,
            "url": item.url,
            "wishlist_id": item.wishlist_id,
            "owner": (owner.full_name or owner.username) if owner else None,
            "state": "paused" if item.price_paused_at is not None else "struggling",
            "reason_code": item.price_fail_reason,
            "reason": price_health.reason_label(item.price_fail_reason),
            "reason_help": price_health.reason_help(item.price_fail_reason),
            "failures": item.price_fail_count or 0,
            "failing_since": item.price_fail_since.isoformat() if item.price_fail_since else None,
            "paused_at": item.price_paused_at.isoformat() if item.price_paused_at else None,
            "last_checked": item.last_price_check.isoformat() if item.last_price_check else None,
            "watchers": db.query(ItemWatch).filter(ItemWatch.item_id == item.id).count(),
        })
    rows.sort(key=lambda row: (row["state"] != "paused", -row["failures"], row["title"] or ""))
    paused = sum(1 for row in rows if row["state"] == "paused")
    return {
        "settings": _price_watch_settings(db),
        "paused": paused,
        "struggling": len(rows) - paused,
        "items": rows,
    }


@router.post("/price-watch/clear-all")
async def clear_all_paused_price_watch(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    paused = db.query(Item).filter(Item.price_paused_at.isnot(None)).all()
    for item in paused:
        price_health.reset_price_health(item)
    db.commit()
    return {"cleared": len(paused)}


@router.post("/price-watch/{item_id}/clear")
async def clear_price_watch(
    item_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    price_health.reset_price_health(item)
    db.commit()
    return {"cleared": 1}


@router.get("/users")
async def list_all_users(
    skip: int = 0,
    limit: int = 100,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """List all users with full details (admin only)."""
    users = db.query(User).offset(skip).limit(limit).all()
    
    return [
        {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "full_name": user.full_name,
            "birthday": user.birthday,
            "timezone": user.timezone,
            "country_code": user.country_code,
            "preferred_currency": user.preferred_currency,
            "avatar_url": user.avatar_url,
            "is_active": user.is_active,
            "is_admin": user.is_admin,
            "mfa_enabled": user.mfa_enabled,
            "oauth_provider": user.oauth_provider,
            "created_at": user.created_at,
            "last_login": user.last_login,
            "tour_pending": bool(user.tour_pending),
            "tour_completed_at": user.tour_completed_at,
        }
        for user in users
    ]


@router.put("/users/{user_id}/activate")
async def activate_user(
    user_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Activate a user account (admin only)."""
    user = db.query(User).filter(User.id == user_id).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_active = True
    db.commit()
    
    return {"message": "User activated successfully"}


@router.put("/users/{user_id}/deactivate")
async def deactivate_user(
    user_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Deactivate a user account (admin only)."""
    user = db.query(User).filter(User.id == user_id).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.is_admin:
        raise HTTPException(status_code=400, detail="Cannot deactivate admin users")
    
    user.is_active = False
    db.commit()
    
    return {"message": "User deactivated successfully"}


@router.put("/users/{user_id}/make-admin")
async def make_admin(
    user_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Grant admin privileges to a user (admin only)."""
    user = db.query(User).filter(User.id == user_id).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_admin = True
    db.commit()
    
    return {"message": "User granted admin privileges"}


@router.post("/users/{user_id}/tour")
async def schedule_user_tour(
    user_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.tour_pending = True
    db.commit()
    return {"message": "The tour will start the next time this user signs in"}


@router.patch("/users/{user_id}/profile")
async def admin_update_user_profile(
    user_id: int,
    full_name: Optional[str] = Form(None),
    birthday: Optional[str] = Form(None),
    timezone: Optional[str] = Form(None),
    country_code: Optional[str] = Form(None),
    preferred_currency: Optional[str] = Form(None),
    avatar_url: Optional[str] = Form(None),
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Update a user's profile fields (admin only)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if full_name is not None:
        user.full_name = full_name.strip() or None
    if birthday is not None:
        user.birthday = birthday.strip() or None
    if timezone is not None:
        user.timezone = timezone.strip() or None
    if country_code is not None:
        user.country_code = country_code.strip() or None
    if preferred_currency is not None:
        user.preferred_currency = preferred_currency.strip() or None
    if avatar_url is not None:
        user.avatar_url = avatar_url.strip() or None

    db.commit()
    return {"message": "User profile updated"}


@contextmanager
def _backup_errors():
    try:
        yield
    except backup_store.BackupError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except database_recovery.IncompatibleBackup as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (HTTPException, ClientDisconnect):
        raise
    except Exception as exc:
        logger.error("Database backup operation failed (%s)", type(exc).__name__)
        detail = str(exc) if isinstance(exc, RuntimeError) else "Check database connectivity, privileges and available disk space."
        raise HTTPException(status_code=500, detail=f"Database backup operation failed. {detail}") from exc


@router.post("/backup")
@limiter.limit("4/hour")
def create_backup(request: Request, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        name = backup_store.create("manual")
        return {"message": "Backup created successfully", "filename": name,
                "download_url": f"/api/admin/backup/download/{name}"}


@router.get("/backup/download/{filename}")
def download_backup(filename: str, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        # Keep the open descriptor even if retention unlinks the archive during transfer.
        with backup_store.locked(shared=True):
            stream = backup_store.archive_path(filename).open("rb")
            size = os.fstat(stream.fileno()).st_size

        def chunks():
            with stream:
                yield from iter(lambda: stream.read(backup_store.CHUNK), b"")

        return StreamingResponse(chunks(), media_type="application/gzip",
                                 headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                          "Content-Length": str(size), "Cache-Control": "no-store"},
                                 background=BackgroundTask(stream.close))


@router.post("/backup/import")
@limiter.limit("4/hour")
async def import_backup(request: Request, filename: str, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        backup_store.archive_path(filename, existing=False)
        backup_store.ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=backup_store.ROOT) as tmp:
            staged = Path(tmp) / "upload"
            total = 0
            with staged.open("wb") as destination:
                async for chunk in request.stream():
                    total += len(chunk)
                    if total > backup_store.MAX_ARCHIVE:
                        raise backup_store.BackupError("Archive exceeds the 256 MiB limit.", 413)
                    await run_in_threadpool(destination.write, chunk)
            return await run_in_threadpool(backup_store.import_archive, staged, filename)


@router.get("/backup/list")
def list_backups(current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors(), backup_store.locked(shared=True):
        return {"backups": backup_store.inventory(backup_store.state())}


class BackupProtection(BaseModel):
    pinned: bool


@router.put("/backup/pin/{filename}")
def pin_backup(filename: str, model: BackupProtection, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        backup_store.protect(filename, model.pinned)
        return {"pinned": model.pinned}


@router.delete("/backup/{filename}")
def delete_backup(filename: str, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        backup_store.delete(filename)
        return {"message": "Backup deleted"}


@router.post("/backup/restore/{filename}")
@limiter.limit("2/hour")
def restore_backup(request: Request, filename: str, current_admin: User = Depends(get_current_active_admin)):
    with _backup_errors():
        return backup_store.restore(filename)


@router.get("/groups")
async def list_groups(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """List all groups with member counts (admin only)."""
    groups = db.query(Group).order_by(Group.name).all()
    return [
        {
            "id": g.id,
            "name": g.name,
            "description": g.description,
            "member_count": len(g.members),
            "created_at": g.created_at,
        }
        for g in groups
    ]


@router.post("/groups")
async def create_group(
    name: str = Form(...),
    description: Optional[str] = Form(None),
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Create a new group (admin only)."""
    existing = db.query(Group).filter(Group.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail="A group with that name already exists")
    group = Group(name=name.strip(), description=description, created_by=current_admin.id)
    db.add(group)
    db.commit()
    db.refresh(group)
    return {"message": "Group created", "group_id": group.id}


@router.delete("/groups/{group_id}")
async def delete_group(
    group_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Delete a group and all its memberships (admin only)."""
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    db.delete(group)
    db.commit()
    return {"message": "Group deleted"}


@router.get("/groups/{group_id}/members")
async def list_group_members(
    group_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """List members of a group (admin only)."""
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return [
        {
            "user_id": m.user.id,
            "username": m.user.username,
            "full_name": m.user.full_name,
            "avatar_url": m.user.avatar_url,
            "email": m.user.email,
            "joined_at": m.joined_at,
        }
        for m in group.members
    ]


@router.post("/groups/{group_id}/members")
async def add_group_member(
    group_id: int,
    user_id: int = Form(...),
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Add a user to a group (admin only)."""
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    existing = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="User is already in this group")
    member = GroupMember(group_id=group_id, user_id=user_id)
    db.add(member)
    db.commit()

    # Propagate group-level wishlist shares to the new member
    from app.api.groups import _propagate_group_shares, _notify_user_added_to_group
    _propagate_group_shares(db, group_id, user)
    _notify_user_added_to_group(db, user, group, current_admin.username)

    return {"message": "User added to group"}


@router.delete("/groups/{group_id}/members/{user_id}")
async def remove_group_member(
    group_id: int,
    user_id: int,
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Remove a user from a group (admin only)."""
    member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if not member:
        raise HTTPException(status_code=404, detail="Membership not found")
    db.delete(member)
    db.commit()
    return {"message": "User removed from group"}


@router.get("/stats")
async def get_system_stats(
    current_admin: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """Get system statistics (admin only)."""
    from app.models.wishlist import WishList, Item, Purchase, ItemReservation
    from app.models.achievement import UserAchievement
    from app.models.group import Group, SecretSantaEvent

    stats = {
        "total_users": db.query(User).count(),
        "active_users": db.query(User).filter(User.is_active == True).count(),
        "admin_users": db.query(User).filter(User.is_admin == True).count(),
        "total_wishlists": db.query(WishList).count(),
        "total_items": db.query(Item).count(),
        "purchased_items": db.query(Purchase).count(),
        "total_achievements_earned": db.query(UserAchievement).filter(
            UserAchievement.is_completed == True
        ).count(),
        "total_groups": db.query(Group).count(),
        "secret_santa_events": db.query(SecretSantaEvent).count(),
        "active_reservations": db.query(ItemReservation).count(),
    }
    
    return stats

@router.get("/dev-mode")
async def get_dev_mode(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current dev mode settings. Admin only."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    from app import state as app_state
    return {"achievement_dev_mode": app_state.achievement_dev_mode}


@router.post("/dev-mode")
async def set_dev_mode(
    achievement_dev_mode: bool = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Toggle dev mode settings. Admin only."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    from app import state as app_state
    app_state.achievement_dev_mode = achievement_dev_mode
    return {"achievement_dev_mode": app_state.achievement_dev_mode}


@router.delete("/user-achievements")
async def reset_user_achievements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Reset all achievement progress for the current admin user."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    from app.models.achievement import UserAchievement
    db.query(UserAchievement).filter(UserAchievement.user_id == current_user.id).delete()
    db.commit()
    return {"message": "All your achievements have been reset."}


# ── LINK MANAGEMENT ────────────────────────────────────────────────────────────

@router.get("/guest-shares")
def list_admin_guest_shares(
    current_user: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """List all public guest share links across all wishlists."""
    shares = (
        db.query(GuestWishlistShare)
        .order_by(GuestWishlistShare.created_at.desc())
        .all()
    )
    result = []
    for s in shares:
        wishlist = db.query(WishList).filter(WishList.id == s.wishlist_id).first()
        owner = db.query(User).filter(User.id == wishlist.owner_id).first() if wishlist else None
        claim_count = len(s.claims)
        unconfirmed = sum(1 for c in s.claims if not c.management_link_saved_at)
        result.append({
            "id": s.id,
            "token_preview": s.token[:8] + "…",
            "wishlist_id": s.wishlist_id,
            "wishlist_name": wishlist.name if wishlist else "(deleted)",
            "owner_username": owner.username if owner else "(unknown)",
            "label": s.label,
            "created_at": s.created_at,
            "is_active": s.is_active,
            "claim_count": claim_count,
            "unconfirmed_sessions": unconfirmed,
        })
    return result


@router.patch("/guest-shares/{share_id}/deactivate")
def admin_deactivate_guest_share(
    share_id: int,
    current_user: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Deactivate a public guest share link."""
    share = db.query(GuestWishlistShare).filter(GuestWishlistShare.id == share_id).first()
    if not share:
        raise HTTPException(status_code=404, detail="Share not found")
    share.is_active = False
    db.commit()
    return {"message": "Share deactivated"}


@router.get("/guest-claims")
def list_admin_guest_claims(
    share_id: Optional[int] = None,
    current_user: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """List all anonymous guest claims, optionally filtered by share."""
    query = db.query(GuestClaim)
    if share_id:
        query = query.filter(GuestClaim.share_id == share_id)
    claims = query.order_by(GuestClaim.created_at.desc()).all()
    result = []
    for c in claims:
        item = c.item
        wishlist_name = item.wishlist.name if item and item.wishlist else "(deleted)"
        item_title = item.title if item else "(deleted)"
        ua = c.user_agent or ""
        result.append({
            "id": c.id,
            "share_id": c.share_id,
            "wishlist_name": wishlist_name,
            "item_title": item_title,
            "claim_type": c.claim_type,
            "guest_name": c.guest_name,
            "session_preview": c.guest_session_token[:8] + "…",
            "quantity": c.quantity,
            "ip_address": c.ip_address,
            "user_agent_preview": (ua[:80] + "…") if len(ua) > 80 else ua or None,
            "created_at": c.created_at,
            "management_link_saved_at": c.management_link_saved_at,
        })
    return result


@router.get("/invite-links")
def list_admin_invite_links(
    current_user: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """List all share invite links across all wishlists."""
    invites = (
        db.query(ShareInvite)
        .order_by(ShareInvite.created_at.desc())
        .all()
    )
    result = []
    for inv in invites:
        wishlist = db.query(WishList).filter(WishList.id == inv.wishlist_id).first()
        creator = db.query(User).filter(User.id == inv.created_by_user_id).first()
        acceptor = db.query(User).filter(User.id == inv.accepted_by_user_id).first() if inv.accepted_by_user_id else None
        if inv.revoked_at:
            status = "revoked"
        elif inv.accepted_at:
            status = "accepted"
        else:
            status = "active"
        result.append({
            "id": inv.id,
            "token_preview": inv.token[:8] + "…",
            "wishlist_id": inv.wishlist_id,
            "wishlist_name": wishlist.name if wishlist else "(deleted)",
            "created_by": creator.username if creator else "(unknown)",
            "accepted_by": acceptor.username if acceptor else None,
            "can_edit": inv.can_edit,
            "status": status,
            "created_at": inv.created_at,
            "accepted_at": inv.accepted_at,
            "revoked_at": inv.revoked_at,
        })
    return result


@router.delete("/invite-links/{invite_id}")
def admin_revoke_invite_link(
    invite_id: int,
    current_user: User = Depends(get_current_active_admin),
    db: Session = Depends(get_db),
):
    """Revoke a share invite link."""
    invite = db.query(ShareInvite).filter(ShareInvite.id == invite_id).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")
    if invite.revoked_at:
        raise HTTPException(status_code=400, detail="Already revoked")
    from datetime import timezone
    invite.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Invite revoked"}


@router.get("/errors")
async def get_worker_errors(
    current_admin: User = Depends(get_current_active_admin),
):
    """Return recent worker errors from Redis, grouped by category (admin only)."""
    import redis as _redis_lib
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    categories = list(WORKER_ERROR_CATEGORIES)
    result: dict = {}
    try:
        r = _redis_lib.from_url(redis_url, decode_responses=True)
        for cat in categories:
            raw = r.lrange(f"gg:errors:{cat}", 0, 49)
            result[cat] = recent_activity(raw)
    except Exception as exc:
        logger.warning("Could not read worker errors from Redis: %s", exc)
        raise HTTPException(503, "Worker error log unavailable") from exc
    return result


@router.get("/fetch-log")
async def get_fetch_log(
    current_admin: User = Depends(get_current_active_admin),
):
    """Return the last 200 URL fetch attempts from Redis (admin only)."""
    import redis as _redis_lib
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    try:
        r = _redis_lib.from_url(redis_url, decode_responses=True)
        raw = r.lrange("gg:fetch_log", 0, 199)
        return recent_activity(raw)
    except Exception as exc:
        logger.warning("Could not read fetch log from Redis: %s", exc)
        raise HTTPException(503, "Fetch history unavailable") from exc


def group_fetch_failures(entries: list) -> dict:
    groups: dict = {}
    for entry in sorted(entries, key=lambda row: row["ts"]):
        group = groups.setdefault(entry["url"], {
            "url": entry["url"],
            "failures": 0,
            "first_seen": entry["ts"],
            "sources": [],
            "history": [],
        })
        group["failures"] += 1
        group["last_seen"] = entry["ts"]
        group["reason_code"] = entry.get("reason")
        group["tried"] = entry.get("tried") or []
        group["detail"] = entry.get("detail")
        source = entry.get("source")
        if source and source not in group["sources"]:
            group["sources"].append(source)
        group["history"].append({"ts": entry["ts"], "reason_code": entry.get("reason"),
                                 "reason": price_health.reason_label(entry.get("reason"))})
    items = []
    for group in groups.values():
        code = group["reason_code"]
        group["reason"] = price_health.reason_label(code)
        group["reason_help"] = price_health.reason_help(code)
        group["history"] = group["history"][-10:][::-1]
        items.append(group)
    items.sort(key=lambda row: (-row["failures"], -row["last_seen"]))
    return {"total": sum(row["failures"] for row in items), "urls": len(items), "items": items}


@router.get("/fetch-failures")
async def get_fetch_failures(
    current_admin: User = Depends(get_current_active_admin),
):
    import redis as _redis_lib
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    try:
        r = _redis_lib.from_url(redis_url, decode_responses=True)
        raw = r.lrange("gg:fetch_failures", 0, 499)
    except Exception as exc:
        logger.warning("Could not read fetch failures from Redis: %s", exc)
        raise HTTPException(503, "Fetch failures unavailable") from exc
    return group_fetch_failures(recent_activity(raw))


@router.delete("/fetch-failures")
async def clear_fetch_failures(
    current_admin: User = Depends(get_current_active_admin),
):
    import redis as _redis_lib
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    try:
        r = _redis_lib.from_url(redis_url, decode_responses=True)
        r.delete("gg:fetch_failures")
    except Exception as exc:
        logger.warning("Could not clear fetch failures from Redis: %s", exc)
        raise HTTPException(503, "Could not clear fetch failures") from exc
    return {"message": "Fetch failures cleared"}


@router.delete("/errors")
async def clear_worker_errors(
    current_admin: User = Depends(get_current_active_admin),
):
    """Clear all worker errors from Redis (admin only)."""
    import redis as _redis_lib
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    categories = list(WORKER_ERROR_CATEGORIES)
    try:
        r = _redis_lib.from_url(redis_url, decode_responses=True)
        for cat in categories:
            r.delete(f"gg:errors:{cat}")
    except Exception as exc:
        logger.warning("Could not clear worker errors from Redis: %s", exc)
        raise HTTPException(503, "Could not clear worker errors") from exc
    return {"message": "Errors cleared"}
