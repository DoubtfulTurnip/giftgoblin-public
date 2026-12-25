"""Send the "your reservation ends tomorrow" reminders by email and by push (which also shows in the in-app bell)."""
from datetime import datetime, timezone
from typing import Callable

from app.core.reservations import due_for_warning
from app.models.notification import Notification
from app.models.user import User
from app.services.reservation_emails import ExpiringReservation, build_expiry_email

EmailSender = Callable[[str, str, str, str], None]


def build_push(reservations: list[ExpiringReservation]) -> tuple[str, str]:
    titles = [r.item_title for r in reservations]
    if len(titles) == 1:
        return (
            "Your reservation ends tomorrow",
            f"{titles[0]} goes back to being available to others tomorrow unless you buy it.",
        )
    shown = ", ".join(titles[:2])
    more = len(titles) - 2
    tail = f" and {more} more" if more > 0 else ""
    return (
        f"{len(titles)} reservations end tomorrow",
        f"{shown}{tail} go back to being available to others tomorrow unless you buy them.",
    )


def send_expiry_warnings(
    db,
    send_email: EmailSender,
    wrap_html: Callable[[str], str],
    frontend_url: str = "",
    now: datetime | None = None,
) -> dict:
    """One email and one push per person, covering everything of theirs that ends within 24 hours.

    Each channel follows the person's own setting. A reservation is only ever warned about once,
    even if both channels are off.
    """
    now = now or datetime.now(timezone.utc)
    by_user: dict[int, list] = {}
    for reservation in due_for_warning(db, now):
        by_user.setdefault(reservation.user_id, []).append(reservation)

    emails = pushes = 0
    for user_id, rows in by_user.items():
        user = db.query(User).filter(User.id == user_id).first()
        active = bool(user and user.is_active)
        wants_email = active and bool(user.email) and bool(user.notify_reservation_reminders)
        wants_push = active and bool(user.notify_reservation_push)

        if wants_email or wants_push:
            entries = []
            for r in sorted(rows, key=lambda r: r.expires_at):
                item = r.item
                wishlist = item.wishlist
                owner = db.query(User).filter(User.id == wishlist.owner_id).first()
                entries.append(ExpiringReservation(
                    item_title=item.title,
                    wishlist_name=wishlist.name,
                    owner_name=(owner.full_name or owner.username) if owner else "Someone",
                    wishlist_id=wishlist.id,
                    expires_at=r.expires_at,
                ))
            if wants_email:
                subject, text_body, content = build_expiry_email(
                    user.full_name or user.username, entries, frontend_url, user.timezone,
                )
                send_email(user.email, subject, text_body, wrap_html(content))
                emails += 1
            if wants_push:
                title, body = build_push(entries)
                wishlist_ids = {e.wishlist_id for e in entries}
                link = f"/wishlists/{next(iter(wishlist_ids))}" if len(wishlist_ids) == 1 else "/shared"
                db.add(Notification(user_id=user.id, title=title, body=body, link=link))
                pushes += 1

        for r in rows:
            r.expiry_warning_sent_at = now
        db.commit()

    return {"emails": emails, "pushes": pushes}
