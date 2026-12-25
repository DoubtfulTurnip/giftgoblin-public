"""Achievement checking and awarding service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.achievement import Achievement, UserAchievement
from app.models.wishlist import Item, WishList


def check_and_award(db: Session, user_id: int) -> list:
    """Check all count-based achievements for a user and award newly met ones.
    Returns list of dicts for newly awarded achievements: [{"name": ..., "icon": ..., "points": ...}]
    """
    try:
        from app import state as app_state
        if app_state.achievement_dev_mode:
            return []
    except Exception:
        pass

    newly_awarded = []
    try:
        # Gather user stats
        wishlist_count = (
            db.query(func.count(WishList.id))
            .filter(WishList.owner_id == user_id)
            .scalar()
            or 0
        )
        item_count = (
            db.query(func.count(Item.id))
            .join(WishList, Item.wishlist_id == WishList.id)
            .filter(WishList.owner_id == user_id)
            .scalar()
            or 0
        )

        # Items added in the last 7 days (rolling window) — used for "On Fire"
        seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
        items_this_week = (
            db.query(func.count(Item.id))
            .join(WishList, Item.wishlist_id == WishList.id)
            .filter(WishList.owner_id == user_id, Item.created_at >= seven_days_ago)
            .scalar()
            or 0
        )

        # Map achievement names to the relevant stat
        stat_map: dict[str, int] = {
            "List Maker": wishlist_count,
            "First Wish": item_count,
            "Collector": item_count,
            "On Fire": items_this_week,  # true 7-day rolling window
            "Priority Setter": item_count,
        }

        achievements = (
            db.query(Achievement)
            .filter(Achievement.requirement_type == "count")
            .all()
        )

        for ach in achievements:
            stat_value = stat_map.get(ach.name)
            if stat_value is None:
                continue  # Skip achievements we don't have a stat for

            ua = (
                db.query(UserAchievement)
                .filter(
                    UserAchievement.user_id == user_id,
                    UserAchievement.achievement_id == ach.id,
                )
                .first()
            )

            if ua is None:
                ua = UserAchievement(
                    user_id=user_id,
                    achievement_id=ach.id,
                    progress=0,
                    is_completed=False,
                )
                db.add(ua)

            ua.progress = stat_value

            if (
                not ua.is_completed
                and ach.requirement_value is not None
                and stat_value >= ach.requirement_value
            ):
                ua.is_completed = True
                ua.completed_at = datetime.now(timezone.utc)
                newly_awarded.append({"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0})

        db.commit()
        return newly_awarded
    except Exception:
        # Never let achievement errors break the main request
        db.rollback()
        return []

def check_price_achievements(db: Session, user_id: int, item_price: float, item_currency: str) -> list:
    """Check price-threshold achievements when an item is added.
    Converts item price to USD for comparison.
    """
    try:
        from app import state as app_state
        if app_state.achievement_dev_mode:
            return []
    except Exception:
        pass

    newly_awarded = []
    try:
        # Convert price to USD
        price_usd = item_price
        if item_currency and item_currency.upper() != 'USD':
            try:
                from app.core.currency import get_exchange_rate
                rate = get_exchange_rate(item_currency.upper(), 'USD')
                if rate:
                    price_usd = item_price * rate
            except Exception:
                pass  # Use raw price if conversion fails

        # Check price_usd achievements (must exceed threshold)
        price_ach = db.query(Achievement).filter(
            Achievement.requirement_type == 'price_usd'
        ).all()

        for ach in price_ach:
            if ach.requirement_value is None:
                continue
            ua = (
                db.query(UserAchievement)
                .filter(UserAchievement.user_id == user_id, UserAchievement.achievement_id == ach.id)
                .first()
            )
            if ua is None:
                ua = UserAchievement(user_id=user_id, achievement_id=ach.id, progress=0)
                db.add(ua)
            if not ua.is_completed and price_usd >= ach.requirement_value:
                ua.is_completed = True
                ua.progress = int(price_usd)
                ua.completed_at = datetime.now(timezone.utc)
                newly_awarded.append({"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0})

        # Check price_usd_max achievements (must be UNDER threshold -- Bargain Hunter)
        max_ach = db.query(Achievement).filter(
            Achievement.requirement_type == 'price_usd_max'
        ).all()

        for ach in max_ach:
            if ach.requirement_value is None:
                continue
            ua = (
                db.query(UserAchievement)
                .filter(UserAchievement.user_id == user_id, UserAchievement.achievement_id == ach.id)
                .first()
            )
            if ua is None:
                ua = UserAchievement(user_id=user_id, achievement_id=ach.id, progress=0)
                db.add(ua)
            if not ua.is_completed and price_usd <= ach.requirement_value:
                ua.is_completed = True
                ua.progress = int(price_usd)
                ua.completed_at = datetime.now(timezone.utc)
                newly_awarded.append({"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0})

        db.commit()
        return newly_awarded
    except Exception:
        db.rollback()
        return []


def _award_named(db: Session, user_id: int, achievement_name: str) -> list:
    """Award a single achievement by exact name. Returns list of newly awarded dicts."""
    try:
        from app import state as app_state
        if app_state.achievement_dev_mode:
            return []
    except Exception:
        pass

    try:
        ach = db.query(Achievement).filter(Achievement.name == achievement_name).first()
        if not ach:
            return []
        ua = (
            db.query(UserAchievement)
            .filter(UserAchievement.user_id == user_id, UserAchievement.achievement_id == ach.id)
            .first()
        )
        if ua and ua.is_completed:
            return []
        if ua is None:
            ua = UserAchievement(user_id=user_id, achievement_id=ach.id, progress=0)
            db.add(ua)
        ua.is_completed = True
        ua.progress = 1
        ua.completed_at = datetime.now(timezone.utc)
        db.commit()
        return [{"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0}]
    except Exception:
        db.rollback()
        return []


SELF_GIFTING_TARGET = 3


def check_self_gifting_achievement(db: Session, user_id: int) -> list:
    """Award 'Treat Yo Self' when a user has bought several things off their own wishlists."""
    try:
        count = (
            db.query(func.count(Item.id))
            .join(WishList, WishList.id == Item.wishlist_id)
            .filter(
                WishList.owner_id == user_id,
                Item.bought_by_user_id == user_id,
                Item.bought_marked_at.isnot(None),
            )
            .scalar()
            or 0
        )
    except Exception:
        return []
    if count < SELF_GIFTING_TARGET:
        return []
    return _award_named(db, user_id, "Treat Yo Self")


def check_bug_report_achievement(db: Session, user_id: int) -> list:
    """Award 'Bug Hunter' when user submits a bug report."""
    return _award_named(db, user_id, "Bug Hunter")


def check_feature_request_achievement(db: Session, user_id: int) -> list:
    """Award 'Product Thinker' when user submits a feature request."""
    return _award_named(db, user_id, "Product Thinker")


def check_vote_achievement(db: Session, user_id: int) -> list:
    """Award 'Community Voice' when user casts their first vote."""
    return _award_named(db, user_id, "Community Voice")


def check_secret_santa_achievement(db: Session, user_id: int) -> list:
    """Award 'Secret Santa' when user participates in a draw."""
    return _award_named(db, user_id, "Secret Santa")


def _guest_email_matches(db: Session, email: str) -> bool:
    from app.models.group import SecretSantaParticipant

    key = email.strip().lower()
    santa_guest = (
        db.query(SecretSantaParticipant.id)
        .filter(
            func.lower(func.trim(SecretSantaParticipant.email)) == key,
            SecretSantaParticipant.source != "member",
            SecretSantaParticipant.status != "removed",
        )
        .first()
    )
    if santa_guest is not None:
        return True
    return (
        db.query(Item.id)
        .filter(func.lower(func.trim(Item.bought_by_email)) == key, Item.bought_by_user_id.is_(None))
        .first()
        is not None
    )


def check_guest_to_member_achievement(db: Session, user) -> list:
    """Award 'Guest of Honour' when a signed-in account matches an email given earlier as a guest."""
    try:
        email = (getattr(user, "email", None) or "").strip()
        if not email or not _guest_email_matches(db, email):
            return []
        return _award_named(db, user.id, "Guest of Honour")
    except Exception:
        db.rollback()
        return []


def _get_user_local_now(user) -> datetime:
    """Return the current datetime in the user's local timezone (fallback: UTC)."""
    try:
        from dateutil.tz import gettz
        now_utc = datetime.now(timezone.utc)
        if user and user.timezone:
            tz = gettz(user.timezone)
            if tz:
                return now_utc.astimezone(tz)
    except Exception:
        pass
    return datetime.now(timezone.utc)


def check_birthday_achievement(db: Session, user_id: int) -> list:
    """Award 'Birthday Star' when user logs in on their birthday."""
    try:
        from app.models.user import User
        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.birthday:
            return []
        local_now = _get_user_local_now(user)
        if user.birthday.month == local_now.month and user.birthday.day == local_now.day:
            return _award_named(db, user_id, "Birthday Star")
    except Exception:
        pass
    return []


def check_night_owl_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Night Owl' when user adds an item between midnight and 5am local time."""
    try:
        local_now = _get_user_local_now(user)
        if 0 <= local_now.hour < 5:
            return _award_named(db, user_id, "Night Owl")
    except Exception:
        pass
    return []


def check_new_year_achievement(db: Session, user_id: int, user) -> list:
    """Award 'New Year New Wishes' when user creates a wishlist on January 1st."""
    try:
        local_now = _get_user_local_now(user)
        if local_now.month == 1 and local_now.day == 1:
            return _award_named(db, user_id, "New Year New Wishes")
    except Exception:
        pass
    return []


def check_christmas_list_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Christmas List' when user creates a wishlist in December."""
    try:
        local_now = _get_user_local_now(user)
        if local_now.month == 12:
            return _award_named(db, user_id, "Christmas List")
    except Exception:
        pass
    return []


def check_holiday_spirit_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Holiday Spirit' for 10 purchases made in December (progress-tracked)."""
    try:
        from datetime import timedelta
        from app.models.wishlist import Purchase
        local_now = _get_user_local_now(user)
        if local_now.month != 12:
            return []
        dec_start = datetime(local_now.year, 12, 1, tzinfo=timezone.utc)
        count = (
            db.query(func.count(Purchase.id))
            .filter(Purchase.buyer_id == user_id, Purchase.purchased_at >= dec_start)
            .scalar()
            or 0
        )
        ach = db.query(Achievement).filter(Achievement.name == "Holiday Spirit").first()
        if not ach:
            return []
        ua = (
            db.query(UserAchievement)
            .filter(UserAchievement.user_id == user_id, UserAchievement.achievement_id == ach.id)
            .first()
        )
        if ua is None:
            ua = UserAchievement(user_id=user_id, achievement_id=ach.id, progress=0)
            db.add(ua)
        ua.progress = count
        if not ua.is_completed and count >= (ach.requirement_value or 10):
            ua.is_completed = True
            ua.completed_at = datetime.now(timezone.utc)
            db.commit()
            return [{"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0}]
        db.commit()
    except Exception:
        db.rollback()
    return []


def check_easter_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Easter Egg Hunter' during Good Friday through Easter Monday."""
    try:
        from dateutil.easter import easter
        from datetime import timedelta
        local_now = _get_user_local_now(user)
        today = local_now.date()
        easter_sunday = easter(today.year)
        good_friday = easter_sunday - timedelta(days=2)
        easter_monday = easter_sunday + timedelta(days=1)
        if good_friday <= today <= easter_monday:
            return _award_named(db, user_id, "Easter Egg Hunter")
    except Exception:
        pass
    return []


def check_valentine_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Be My Valentine' when user creates a wishlist on February 14th."""
    try:
        local_now = _get_user_local_now(user)
        if local_now.month == 2 and local_now.day == 14:
            return _award_named(db, user_id, "Be My Valentine")
    except Exception:
        pass
    return []


def check_halloween_achievement(db: Session, user_id: int, user) -> list:
    """Award 'Trick or Treat' when user adds an item on October 31st."""
    try:
        local_now = _get_user_local_now(user)
        if local_now.month == 10 and local_now.day == 31:
            return _award_named(db, user_id, "Trick or Treat")
    except Exception:
        pass
    return []


def check_persistent_reporter_achievement(db: Session, user_id: int) -> list:
    """Award 'Persistent Reporter' after submitting 5 bug reports or feature requests."""
    try:
        from app.models.bug_report import BugReport
        count = (
            db.query(func.count(BugReport.id))
            .filter(BugReport.user_id == user_id)
            .scalar()
            or 0
        )
        ach = db.query(Achievement).filter(Achievement.name == "Persistent Reporter").first()
        if not ach:
            return []
        ua = (
            db.query(UserAchievement)
            .filter(UserAchievement.user_id == user_id, UserAchievement.achievement_id == ach.id)
            .first()
        )
        if ua is None:
            ua = UserAchievement(user_id=user_id, achievement_id=ach.id, progress=0)
            db.add(ua)
        ua.progress = count
        if not ua.is_completed and count >= (ach.requirement_value or 5):
            ua.is_completed = True
            ua.completed_at = datetime.now(timezone.utc)
            db.commit()
            return [{"name": ach.name, "icon": ach.icon or "trophy", "points": ach.points or 0}]
        db.commit()
    except Exception:
        db.rollback()
    return []
