from datetime import datetime, timedelta, timezone

RESERVATION_DAYS = 7
WARNING_HOURS = 24


def new_expiry(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) + timedelta(days=RESERVATION_DAYS)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def due_for_warning(db, now: datetime | None = None):
    """Signed-in reservations ending within WARNING_HOURS that have not been warned about yet."""
    from app.models.wishlist import ItemReservation

    now = now or datetime.now(timezone.utc)
    return (
        db.query(ItemReservation)
        .filter(
            ItemReservation.expires_at.isnot(None),
            ItemReservation.expires_at > now,
            ItemReservation.expires_at <= now + timedelta(hours=WARNING_HOURS),
            ItemReservation.expiry_warning_sent_at.is_(None),
        )
        .all()
    )


def expire_reservations(db, now: datetime | None = None) -> int:
    """Delete reservations (signed-in and guest) whose time is up, making the items available again."""
    from app.models.wishlist import GuestClaim, ItemReservation

    now = now or datetime.now(timezone.utc)
    removed = (
        db.query(ItemReservation)
        .filter(ItemReservation.expires_at.isnot(None), ItemReservation.expires_at <= now)
        .delete(synchronize_session=False)
    )
    removed += (
        db.query(GuestClaim)
        .filter(
            GuestClaim.claim_type == "reserve",
            GuestClaim.expires_at.isnot(None),
            GuestClaim.expires_at <= now,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return removed
