import logging
import threading
from datetime import timedelta, timezone
from typing import Callable, Literal

from sqlalchemy.orm import Session

from app.core import mailer
from app.core.config import settings
from app.core.email_templates import simple_email, url_for
from app.models.group import SecretSantaAssignment, SecretSantaEvent, SecretSantaParticipant
from app.models.notification import Notification
from app.services.santa import SantaError, _now

logger = logging.getLogger(__name__)

Message = tuple[str, str, str, str]


def _dispatch(fn: Callable, *args) -> None:
    threading.Thread(target=fn, args=args, daemon=True).start()


def _deliver(messages: list[Message]) -> None:
    for to, subject, text, html_body in messages:
        try:
            mailer.send_email(to, subject, text, html_body)
        except Exception:
            logger.exception("Secret Santa email to %s failed", to)


def _send(messages: list[Message]) -> None:
    if not messages:
        return
    try:
        _dispatch(_deliver, messages)
    except Exception:
        logger.exception("Could not start Secret Santa email thread")


def _build(
    subject: str,
    heading: str,
    paragraphs: list[str],
    to: str,
    button_label: str | None = None,
    button_url: str | None = None,
) -> Message:
    mail = simple_email(subject, heading, paragraphs, _front(), button_label, button_url)
    return to, mail.subject, mail.text, mail.html


def _front() -> str:
    return settings.FRONTEND_URL.rstrip("/")


def _my_url(event: SecretSantaEvent, p: SecretSantaParticipant) -> str:
    return url_for(_front(), f"/santa/open/{event.group_id}/{event.id}")


def _address(p: SecretSantaParticipant) -> str | None:
    if p.source == "member" and p.user is not None and p.user.email:
        return p.user.email
    return p.email or (p.user.email if p.user is not None else None)


def _wants_mail(p: SecretSantaParticipant) -> bool:
    return bool(_address(p)) and bool(p.email_nudges)


def _active(event: SecretSantaEvent) -> list[SecretSantaParticipant]:
    return sorted((p for p in event.participants if p.status == "in"), key=lambda p: p.id)


def _hi(p: SecretSantaParticipant) -> str:
    return f"Hi {p.display_name},"


def _split(targets: list[SecretSantaParticipant]) -> tuple[list[SecretSantaParticipant], int]:
    ok = [p for p in targets if _wants_mail(p)]
    return ok, len(targets) - len(ok)


_SYMBOLS = {"NZD": "$", "AUD": "$", "USD": "$", "CAD": "$", "GBP": "\u00a3", "EUR": "\u20ac"}


def _money(amount: float, currency: str | None) -> str:
    code = (currency or "USD").upper()
    number = f"{amount:,.2f}"
    symbol = _SYMBOLS.get(code)
    return f"{symbol}{number} {code}" if symbol else f"{code} {number}"


def _draw_done_message(event: SecretSantaEvent, p: SecretSantaParticipant) -> Message:
    button_label = button_url = None
    if p.user_id is not None:
        where = "Sign in to GiftGoblin and open the Secret Santa page to find out who you have."
        button_label, button_url = "Open Secret Santa", _my_url(event, p)
    else:
        where = "Open your personal page, using the link you saved when you joined, to find out who you have."
    paragraphs = [_hi(p), f"The draw for {event.name} has been done.", where, "Keep it secret!"]
    extra = []
    if event.budget:
        extra.append(f"The budget is {_money(event.budget, event.currency)}.")
    paragraphs[3:3] = extra
    return _build(
        f"The Secret Santa draw is done: {event.name}",
        "The Secret Santa draw is done",
        paragraphs,
        _address(p),
        button_label,
        button_url,
    )


def send_draw_done(db: Session, event: SecretSantaEvent) -> dict:
    db.refresh(event)
    if event.status == "ended":
        return {"sent": 0, "skipped": len(_active(event))}
    targets, skipped = _split(_active(event))
    _send([_draw_done_message(event, p) for p in targets])
    return {"sent": len(targets), "skipped": skipped}


GIFT_REMINDER_GAP = timedelta(days=7)


def _check_gift_reminder_gap(event: SecretSantaEvent) -> None:
    last = event.gift_reminder_sent_at
    if last is None:
        return
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    wait = last + GIFT_REMINDER_GAP - _now()
    if wait > timedelta(0):
        days = max(1, -(-int(wait.total_seconds()) // 86400))
        raise SantaError(
            429,
            f"A reminder went out recently. To keep inboxes happy, you can send another in {days} "
            f"{'day' if days == 1 else 'days'}.",
        )


def _not_opened_message(event: SecretSantaEvent, p: SecretSantaParticipant) -> Message:
    return _build(
        f"Please join in: {event.name}",
        "You have not opened your Secret Santa page yet",
        [
            _hi(p),
            f"{event.name} is under way and you have not opened your personal page yet.",
            "Please open it using the link you saved when you joined, or ask the organiser for a new one.",
        ],
        _address(p),
    )


def _gift_reminder_message(event: SecretSantaEvent, p: SecretSantaParticipant) -> Message:
    button_label = button_url = None
    if p.user_id is not None:
        button_label, button_url = "Open Secret Santa", _my_url(event, p)
        where = "Their likes, dislikes and wishlist are waiting on your Secret Santa page."
    else:
        where = "Their likes, dislikes and wishlist are waiting on your personal page. Use the link you saved when you joined."
    paragraphs = [
        _hi(p),
        f"Christmas is getting closer, and someone in {event.name} is counting on you to make it a little more magical.",
        "There is no rush, but now is a good time to start thinking about what would make them smile.",
        where,
    ]
    if event.budget:
        paragraphs.append(f"The budget is {_money(event.budget, event.currency)}.")
    paragraphs.append("Keep it a secret and enjoy the surprise!")
    return _build(
        f"The Christmas surprise is coming: {event.name}",
        "Your Secret Santa gift is waiting to be found",
        paragraphs,
        _address(p),
        button_label,
        button_url,
    )


def send_nudges(
    db: Session,
    event: SecretSantaEvent,
    kind: Literal["not_opened", "gift_reminder", "draw_done"],
) -> dict:
    if kind == "draw_done":
        if event.status not in ("drawn", "complete"):
            raise SantaError(400, "The draw has not happened yet.")
        return send_draw_done(db, event)
    if kind == "not_opened":
        if event.status not in ("pending", "drawn"):
            raise SantaError(400, "This Secret Santa is no longer waiting on anyone to open their page.")
        targets = [p for p in _active(event) if p.user_id is None and p.last_seen_at is None]
        make = _not_opened_message
    elif kind == "gift_reminder":
        if event.status != "drawn":
            raise SantaError(400, "There are no gifts to remind people about right now.")
        _check_gift_reminder_gap(event)
        assigned = {a.giver_participant_id for a in event.assignments}
        targets = [p for p in _active(event) if p.id in assigned]
        make = _gift_reminder_message
    else:
        raise SantaError(400, "Unknown reminder type.")
    ok, skipped = _split(targets)
    _send([make(event, p) for p in ok])
    if kind == "gift_reminder" and ok:
        event.gift_reminder_sent_at = _now()
        db.commit()
    return {"sent": len(ok), "skipped": skipped}


def send_join_confirmation(p: SecretSantaParticipant) -> None:
    if not p.email:
        return
    _send([
        _build(
            f"You have joined {p.event.name}",
            "You have joined",
            [
                _hi(p),
                f"You have joined {p.event.name}.",
                "Keep your personal link safe: you need it to come back to your page.",
            ],
            p.email,
        )
    ])


ABOUT_NOTICE_GAP = timedelta(hours=1)


def _about_updated_message(event: SecretSantaEvent, giver: SecretSantaParticipant) -> Message:
    button_label = button_url = None
    if giver.user_id is not None:
        where = "Open Secret Santa to see what they wrote."
        button_label, button_url = "Open Secret Santa", _my_url(event, giver)
    else:
        where = "Open your personal page, using the link you saved when you joined, to see what they wrote."
    return _build(
        f"Your giftee has updated their About me: {event.name}",
        "Your giftee has updated their About me",
        [
            _hi(giver),
            f"The person you are buying a gift for in {event.name} has added or changed their likes, dislikes or notes.",
            where,
        ],
        _address(giver),
        button_label,
        button_url,
    )


def notify_about_updated(db: Session, p: SecretSantaParticipant) -> bool:
    event = p.event
    if event.status != "drawn" or p.status != "in":
        return False
    now = _now()
    last = p.about_notified_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is not None and now - last < ABOUT_NOTICE_GAP:
        return False
    assignment = (
        db.query(SecretSantaAssignment)
        .filter(SecretSantaAssignment.event_id == event.id, SecretSantaAssignment.receiver_participant_id == p.id)
        .first()
    )
    if assignment is None:
        return False
    giver = assignment.giver_participant
    if giver is None or giver.status != "in":
        return False
    p.about_notified_at = now
    if giver.user_id is not None:
        db.add(
            Notification(
                user_id=giver.user_id,
                title="Your giftee updated their About me",
                body=f"Open {event.name} to see what they wrote.",
                link=f"/santa/open/{event.group_id}/{event.id}",
            )
        )
    db.commit()
    if _wants_mail(giver):
        _send([_about_updated_message(event, giver)])
    return True


def send_personal_link(p: SecretSantaParticipant, token: str) -> bool:
    if not p.email:
        return False
    url = f"{_front()}/santa/me/{token}"
    event_name = p.event.name
    _send([
        _build(
            f"Your personal link for {event_name}",
            "Your personal Secret Santa link",
            [
                _hi(p),
                f"Here is your personal link for {event_name}.",
                "Anyone who can read this inbox can open your page, so keep this email private.",
            ],
            p.email,
            "Open My Secret Santa Page",
            url,
        )
    ])
    return True


def _organiser(event: SecretSantaEvent) -> str:
    user = event.creator
    if user is None:
        return "The organiser"
    return (user.full_name or "").strip() or user.username


def notifiable(event: SecretSantaEvent) -> list[SecretSantaParticipant]:
    return [p for p in _active(event) if _address(p)]


def build_cancellation_messages(db: Session, event: SecretSantaEvent) -> list[Message]:
    after_draw = event.status in ("drawn", "complete")
    outcome = (
        "The draw has been cancelled, so you no longer need to buy a gift for your match."
        if after_draw
        else "No draw will take place."
    )
    return [
        _build(
            f"Secret Santa cancelled: {event.name}",
            "Secret Santa cancelled",
            [_hi(p), f"{_organiser(event)} has cancelled {event.name}.", outcome],
            _address(p),
        )
        for p in notifiable(event)
    ]


def send_cancellations(messages: list[Message]) -> None:
    _send(messages)


def email_enabled() -> bool:
    try:
        return bool(mailer._load_config().enabled)
    except Exception:
        return False
