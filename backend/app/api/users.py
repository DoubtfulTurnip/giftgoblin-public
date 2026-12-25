from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.groups import shares_group
from app.models.user import User
from datetime import date, datetime, timezone
from pydantic import BaseModel

router = APIRouter()


@router.get("/me")
async def get_my_profile(current_user: User = Depends(get_current_user)):
    """Get current user's profile."""
    return {
        "id": current_user.id,
        "email": current_user.email,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "birthday": current_user.birthday,
        "is_admin": current_user.is_admin,
        "mfa_enabled": current_user.mfa_enabled,
        "created_at": current_user.created_at,
        "timezone": current_user.timezone,
        "country_code": current_user.country_code,
        "preferred_currency": current_user.preferred_currency,
        "preferred_theme": current_user.preferred_theme,
        "avatar_url": current_user.avatar_url,
        "notify_birthday_reminders": current_user.notify_birthday_reminders,
        "notify_list_updates_digest": current_user.notify_list_updates_digest,
        "notify_group_added": current_user.notify_group_added,
        "notify_reservation_reminders": current_user.notify_reservation_reminders,
        "notify_reservation_push": current_user.notify_reservation_push,
        "profile_visible": current_user.profile_visible,
    }


class TourFinish(BaseModel):
    completed: bool = False


@router.post("/me/tour/finish")
async def finish_tour(
    body: TourFinish,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.tour_pending = False
    if body.completed:
        current_user.tour_completed_at = datetime.now(timezone.utc)
    db.commit()
    return {"tour_pending": False}


@router.put("/me")
async def update_my_profile(
    full_name: Optional[str] = Form(None, max_length=255),
    birthday: Optional[date] = Form(None),
    timezone: Optional[str] = Form(None, max_length=64),
    country_code: Optional[str] = Form(None, max_length=2),
    preferred_currency: Optional[str] = Form(None, max_length=3),
    preferred_theme: Optional[str] = Form(None, max_length=10),
    notify_birthday_reminders: Optional[bool] = Form(None),
    notify_list_updates_digest: Optional[bool] = Form(None),
    notify_group_added: Optional[bool] = Form(None),
    notify_reservation_reminders: Optional[bool] = Form(None),
    notify_reservation_push: Optional[bool] = Form(None),
    avatar_url: Optional[str] = Form(None, max_length=2048),
    size_top: Optional[str] = Form(None, max_length=10),
    size_bottom: Optional[str] = Form(None, max_length=10),
    size_shoe: Optional[str] = Form(None, max_length=10),
    gift_preferences: Optional[str] = Form(None, max_length=2000),
    profile_visible: Optional[bool] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update current user's profile."""
    if full_name is not None:
        current_user.full_name = full_name
    if preferred_theme is not None:
        if preferred_theme in ('light', 'dark', ''):
            current_user.preferred_theme = preferred_theme or None
    if birthday is not None:
        current_user.birthday = birthday
    if timezone is not None:
        current_user.timezone = timezone
    if country_code is not None:
        current_user.country_code = country_code
    if preferred_currency is not None:
        current_user.preferred_currency = preferred_currency
    if notify_birthday_reminders is not None:
        current_user.notify_birthday_reminders = notify_birthday_reminders
    if notify_list_updates_digest is not None:
        current_user.notify_list_updates_digest = notify_list_updates_digest
    if notify_group_added is not None:
        current_user.notify_group_added = notify_group_added
    if notify_reservation_reminders is not None:
        current_user.notify_reservation_reminders = notify_reservation_reminders
    if notify_reservation_push is not None:
        current_user.notify_reservation_push = notify_reservation_push
    if avatar_url is not None:
        current_user.avatar_url = avatar_url
    if size_top is not None:
        current_user.size_top = size_top
    if size_bottom is not None:
        current_user.size_bottom = size_bottom
    if size_shoe is not None:
        current_user.size_shoe = size_shoe
    if gift_preferences is not None:
        current_user.gift_preferences = gift_preferences
    if profile_visible is not None:
        current_user.profile_visible = profile_visible

    db.commit()
    db.refresh(current_user)

    return {
        "message": "Profile updated successfully",
        "user": {
            "id": current_user.id,
            "email": current_user.email,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "birthday": current_user.birthday,
            "timezone": current_user.timezone,
            "country_code": current_user.country_code,
            "preferred_currency": current_user.preferred_currency,
            "notify_birthday_reminders": current_user.notify_birthday_reminders,
            "notify_list_updates_digest": current_user.notify_list_updates_digest,
            "notify_group_added": current_user.notify_group_added,
            "notify_reservation_reminders": current_user.notify_reservation_reminders,
            "notify_reservation_push": current_user.notify_reservation_push,
            "avatar_url": current_user.avatar_url,
            "size_top": current_user.size_top,
            "size_bottom": current_user.size_bottom,
            "size_shoe": current_user.size_shoe,
            "gift_preferences": current_user.gift_preferences,
            "preferred_theme": current_user.preferred_theme,
            "profile_visible": current_user.profile_visible,
        }
    }


@router.get("/dev-mode-status")
async def get_dev_mode_status(
    current_user: User = Depends(get_current_user),
):
    """Return current dev mode state for authenticated users (to show banner)."""
    from app import state as app_state
    return {"achievement_dev_mode": app_state.achievement_dev_mode}


@router.get("/{user_id}")
async def get_user_profile(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a user's public profile."""
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    can_see_private = (
        current_user.is_admin
        or current_user.id == user_id
        or shares_group(db, current_user.id, user_id)
    )

    # Respect the user's profile_visible preference (admins and self always see full profile)
    if not user.profile_visible and current_user.id != user_id and not current_user.is_admin:
        return {"id": user.id, "username": user.username, "profile_hidden": True}

    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "birthday": user.birthday if can_see_private else None,
        "avatar_url": user.avatar_url if can_see_private else None,
        "size_top": user.size_top if can_see_private else None,
        "size_bottom": user.size_bottom if can_see_private else None,
        "size_shoe": user.size_shoe if can_see_private else None,
        "gift_preferences": user.gift_preferences if can_see_private else None,
    }


@router.get("/")
async def list_users(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List all users (admin only for full list, regular users see limited info)."""
    users = db.query(User).offset(skip).limit(limit).all()

    if current_user.is_admin:
        return [
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "full_name": user.full_name,
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "created_at": user.created_at
            }
            for user in users
        ]
    else:
        # Non-admin users see limited info
        return [
            {
                "id": user.id,
                "username": user.username,
                "full_name": user.full_name if user.profile_visible or current_user.id == user.id else None
            }
            for user in users
        ]
