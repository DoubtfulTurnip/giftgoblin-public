import hashlib
import hmac
import logging
import random
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from pydantic import AfterValidator

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.group import (
    GroupMember,
    SecretSantaAssignment,
    SecretSantaEvent,
    SecretSantaExclusion,
    SecretSantaParticipant,
    SecretSantaParticipantWishlist,
)
from app.models.user import User
from app.models.wishlist import GuestWishlistShare

logger = logging.getLogger(__name__)

MAX_PARTICIPANTS = 100
MAX_NAME_LENGTH = 100
PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 15
PIN_ITERATIONS = 120_000
SEED_ATTEMPTS = 3


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 254


def _valid_email(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > MAX_EMAIL_LENGTH or not EMAIL_RE.fullmatch(value):
        raise ValueError("Enter a valid email address.")
    return value


OptionalEmail = Annotated[Optional[str], AfterValidator(_valid_email)]


class SantaError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _clean_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip())


def normalise_name(name: str) -> str:
    return _clean_name(name).lower()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _hash_pin(pin: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), PIN_ITERATIONS).hex()
    return f"{salt}${digest}"


def _check_pin_format(pin: str | None) -> str:
    if pin is None or not re.fullmatch(r"\d{4}", pin):
        raise SantaError(422, "PIN must be exactly 4 digits")
    return pin


def _member_display_name(user: User) -> str:
    return _clean_name(user.full_name or "") or user.username or "Guest"


def _unique_member_name(taken: set[str], user: User) -> tuple[str, str]:
    name = _member_display_name(user)[:MAX_NAME_LENGTH]
    key, n = normalise_name(name), 1
    candidate = name
    while key in taken:
        n += 1
        suffix = f" {n}"
        candidate = f"{name[: MAX_NAME_LENGTH - len(suffix)].rstrip()}{suffix}"
        key = normalise_name(candidate)
    return candidate, key


def seed_participants(db: Session, event: SecretSantaEvent, commit: bool = True) -> None:
    if not commit:
        _seed_once(db, event, commit=False)
        return
    for attempt in range(SEED_ATTEMPTS):
        try:
            _seed_once(db, event)
            return
        except IntegrityError:
            db.rollback()
            if attempt == SEED_ATTEMPTS - 1:
                raise SantaError(409, "Could not add everyone, please try again.")


def _seed_once(db: Session, event: SecretSantaEvent, commit: bool = True) -> None:
    existing = db.query(SecretSantaParticipant).filter(SecretSantaParticipant.event_id == event.id).all()
    seen_users = {p.user_id for p in existing if p.user_id is not None}
    taken = {p.name_key for p in existing}
    added = False
    members = (
        db.query(GroupMember).filter(GroupMember.group_id == event.group_id).order_by(GroupMember.id).all()
    )
    for member in members:
        if member.user_id in seen_users or member.user is None:
            continue
        name, key = _unique_member_name(taken, member.user)
        taken.add(key)
        seen_users.add(member.user_id)
        added = True
        db.add(
            SecretSantaParticipant(
                event_id=event.id,
                user_id=member.user_id,
                source="member",
                display_name=name,
                name_key=key,
                status="in",
            )
        )
    if added:
        db.commit() if commit else db.flush()


def _active_count(db: Session, event: SecretSantaEvent) -> int:
    return (
        db.query(SecretSantaParticipant)
        .filter(SecretSantaParticipant.event_id == event.id, SecretSantaParticipant.status != "removed")
        .count()
    )


def _check_name(display_name: str) -> str:
    name = _clean_name(display_name)
    if not name:
        raise SantaError(422, "Please enter your name.")
    if len(name) > MAX_NAME_LENGTH:
        raise SantaError(422, f"Name must be {MAX_NAME_LENGTH} characters or fewer.")
    return name


def _name_clash(name: str) -> SantaError:
    first = name.split(" ")[0]
    return SantaError(
        409,
        f"There is already a {first} in this Secret Santa. If that is you, open your personal link. "
        f"If not, add your surname, for example {first} B.",
    )


def _find_user_by_email(db: Session, email: str | None) -> User | None:
    key = (email or "").strip().lower()
    if not key:
        return None
    matches = (
        db.query(User)
        .filter(User.is_active.is_(True), func.lower(func.trim(User.email)) == key)
        .limit(2)
        .all()
    )
    return matches[0] if len(matches) == 1 else None


def link_account_by_email(db: Session, p: SecretSantaParticipant) -> bool:
    """Best effort: attach the single active account matching the participant's email."""
    try:
        if p.user_id is not None or p.status == "removed" or not p.email:
            return False
        if lock_event(db, p.event).status == "ended":
            return False
        user = _find_user_by_email(db, p.email)
        if user is None:
            return False
        taken = (
            db.query(SecretSantaParticipant.id)
            .filter(SecretSantaParticipant.event_id == p.event_id, SecretSantaParticipant.user_id == user.id)
            .first()
        )
        if taken is not None:
            return False
        p.user_id = user.id
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
        db.refresh(p)
        return True
    except Exception:
        logger.exception("Linking Secret Santa participant by email failed")
        try:
            db.rollback()
        except Exception:
            pass
        return False


def join_as_guest(
    db: Session,
    event: SecretSantaEvent,
    display_name: str,
    email: str | None,
    about: dict | None,
    pin: str | None,
    source: str = "guest",
) -> tuple[SecretSantaParticipant, str]:
    event = lock_event(db, event)
    if event.status != "pending" or (source != "organiser" and not event.join_enabled):
        raise SantaError(409, "This Secret Santa is not accepting new people.")
    name = _check_name(display_name)
    if pin:
        _check_pin_format(pin)
    key = normalise_name(name)
    clash = (
        db.query(SecretSantaParticipant)
        .filter(SecretSantaParticipant.event_id == event.id, SecretSantaParticipant.name_key == key)
        .first()
    )
    if clash:
        raise _name_clash(name)
    if _active_count(db, event) >= MAX_PARTICIPANTS:
        raise SantaError(409, f"This Secret Santa is full ({MAX_PARTICIPANTS} people).")

    about = about or {}
    token = new_token()
    participant = SecretSantaParticipant(
        event_id=event.id,
        source=source,
        display_name=name,
        name_key=key,
        email=((email or "").strip()[:255] or None),
        token_hash=hash_token(token),
        pin_hash=_hash_pin(pin) if pin else None,
        status="in",
        about_likes=about.get("likes"),
        about_dislikes=about.get("dislikes"),
        about_notes=about.get("notes"),
    )
    db.add(participant)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_clash(name)
    db.refresh(participant)
    link_account_by_email(db, participant)
    return participant, token


def update_participant(
    db: Session,
    p: SecretSantaParticipant,
    display_name: str | None = None,
    email: str | None = None,
    set_email: bool = False,
) -> SecretSantaParticipant:
    if display_name is not None:
        name = _check_name(display_name)
        key = normalise_name(name)
        clash = (
            db.query(SecretSantaParticipant)
            .filter(
                SecretSantaParticipant.event_id == p.event_id,
                SecretSantaParticipant.name_key == key,
                SecretSantaParticipant.id != p.id,
            )
            .first()
        )
        if clash:
            raise _name_clash(name)
        p.display_name = name
        p.name_key = key
    if set_email:
        p.email = (email or "").strip()[:255] or None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _name_clash(display_name or "")
    db.refresh(p)
    if set_email:
        link_account_by_email(db, p)
    return p


def participant_for_user(db: Session, event: SecretSantaEvent, user: User) -> SecretSantaParticipant | None:
    return (
        db.query(SecretSantaParticipant)
        .filter(SecretSantaParticipant.event_id == event.id, SecretSantaParticipant.user_id == user.id)
        .first()
    )


def join_as_user(db: Session, event: SecretSantaEvent, user: User) -> SecretSantaParticipant:
    event = require_active(db, event)
    existing = participant_for_user(db, event, user)
    if existing:
        if existing.status == "removed":
            raise SantaError(403, "You have been removed from this Secret Santa.")
        return existing
    if event.status != "pending" or not event.join_enabled:
        raise SantaError(409, "This Secret Santa is not accepting new people.")
    if _active_count(db, event) >= MAX_PARTICIPANTS:
        raise SantaError(409, f"This Secret Santa is full ({MAX_PARTICIPANTS} people).")
    for _ in range(SEED_ATTEMPTS):
        taken = {
            p.name_key
            for p in db.query(SecretSantaParticipant).filter(SecretSantaParticipant.event_id == event.id).all()
        }
        name, key = _unique_member_name(taken, user)
        participant = SecretSantaParticipant(
            event_id=event.id, user_id=user.id, source="member", display_name=name, name_key=key, status="in"
        )
        db.add(participant)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = participant_for_user(db, event, user)
            if existing:
                return existing
            continue
        db.refresh(participant)
        return participant
    raise SantaError(409, "Could not join, please try again.")


def participant_for_token(db: Session, token: str) -> SecretSantaParticipant:
    participant = (
        db.query(SecretSantaParticipant)
        .filter(SecretSantaParticipant.token_hash == hash_token(token or ""))
        .first()
    )
    if participant is None or participant.status == "removed":
        raise SantaError(404, "Not found")
    participant.last_seen_at = _now()
    db.commit()
    return participant


def regenerate_token(db: Session, p: SecretSantaParticipant) -> str:
    token = new_token()
    p.token_hash = hash_token(token)
    db.commit()
    return token


def set_pin(db: Session, p: SecretSantaParticipant, pin: str) -> None:
    p.pin_hash = _hash_pin(_check_pin_format(pin))
    p.pin_failed = 0
    p.pin_locked_until = None
    db.commit()


def verify_pin(db: Session, p: SecretSantaParticipant, pin: str | None) -> None:
    if not p.pin_hash:
        return
    db.refresh(p, with_for_update=True)
    if not p.pin_hash:
        db.rollback()
        return
    now = _now()
    if p.pin_locked_until is not None:
        if _aware(p.pin_locked_until) > now:
            db.rollback()
            raise SantaError(429, "Too many wrong PIN attempts. Try again in 15 minutes.")
        p.pin_locked_until = None
        p.pin_failed = 0
        db.commit()
        db.refresh(p, with_for_update=True)
    salt, _, expected = p.pin_hash.partition("$")
    supplied = _hash_pin(pin, salt).partition("$")[2] if pin else ""
    if supplied and hmac.compare_digest(supplied, expected):
        if p.pin_failed:
            p.pin_failed = 0
        db.commit()
        return
    p.pin_failed = (p.pin_failed or 0) + 1
    if p.pin_failed >= PIN_MAX_FAILURES:
        p.pin_locked_until = now + timedelta(minutes=PIN_LOCK_MINUTES)
    db.commit()
    raise SantaError(403, "Wrong PIN")


def clear_pin(db: Session, p: SecretSantaParticipant, pin: str) -> None:
    verify_pin(db, p, pin)
    p.pin_hash = None
    p.pin_failed = 0
    p.pin_locked_until = None
    db.commit()


def create_santa_wishlist_shares(
    db: Session,
    giver: SecretSantaParticipant,
    receiver_participant: SecretSantaParticipant,
    commit: bool = True,
) -> list[dict]:
    out = []
    for link in receiver_participant.shared_wishlists:
        if link.wishlist is None:
            continue
        share = (
            db.query(GuestWishlistShare)
            .filter(
                GuestWishlistShare.secret_santa_participant_id == giver.id,
                GuestWishlistShare.wishlist_id == link.wishlist_id,
                GuestWishlistShare.is_active.is_(True),
            )
            .first()
        )
        if share is None:
            share = GuestWishlistShare(
                wishlist_id=link.wishlist_id,
                token=new_token(),
                label="Secret Santa",
                secret_santa_participant_id=giver.id,
            )
            db.add(share)
        out.append({"name": link.wishlist.name, "path": f"/share/{share.token}"})
    if commit:
        db.commit()
    return out


def set_shared_wishlists(db: Session, p: SecretSantaParticipant, wishlist_ids: list[int]) -> None:
    wanted = list(dict.fromkeys(wishlist_ids))
    current = {link.wishlist_id: link for link in p.shared_wishlists}
    for wid in current:
        if wid not in wanted:
            revoke_wishlist_shares(db, p.event, wid)
            p.shared_wishlists.remove(current[wid])
    for wid in wanted:
        if wid not in current:
            p.shared_wishlists.append(SecretSantaParticipantWishlist(wishlist_id=wid))
    p.wishlist_id = wanted[0] if wanted else None
    db.flush()


def reveal(db: Session, p: SecretSantaParticipant, pin: str | None) -> dict:
    event = require_active(db, p.event)
    if event.status not in ("drawn", "complete"):
        raise SantaError(400, "The draw has not happened yet.")
    if p.status != "in":
        raise SantaError(403, "You are no longer part of this Secret Santa.")
    verify_pin(db, p, pin)
    assignment = (
        db.query(SecretSantaAssignment)
        .filter(SecretSantaAssignment.event_id == event.id, SecretSantaAssignment.giver_participant_id == p.id)
        .first()
    )
    if assignment is None or assignment.receiver_participant is None:
        raise SantaError(404, "No match found for you.")
    receiver = assignment.receiver_participant
    shares: list[dict] = []
    if event.status != "complete":
        shares = create_santa_wishlist_shares(db, p, receiver, commit=False)
    if p.revealed_at is None:
        p.revealed_at = _now()
    db.commit()
    return {
        "receiver": {
            "id": receiver.id,
            "display_name": receiver.display_name,
            "likes": receiver.about_likes,
            "dislikes": receiver.about_dislikes,
            "notes": receiver.about_notes,
            "wishlist_share_path": shares[0]["path"] if shares else None,
            "wishlists": shares,
        }
    }


def progress(event: SecretSantaEvent) -> dict:
    live = [p for p in event.participants if p.status != "removed"]
    return {
        "in_count": sum(1 for p in live if p.status == "in"),
        "opted_out_count": sum(1 for p in live if p.status == "opted_out"),
        "opened_count": sum(1 for p in live if p.last_seen_at is not None),
        "revealed_count": sum(1 for p in live if p.revealed_at is not None),
    }


def _generate_derangement(ids: list[int], exclusions: set) -> dict | None:
    for _ in range(200):
        shuffled = ids[:]
        random.shuffle(shuffled)
        assignment = dict(zip(ids, shuffled))
        valid = all(
            assignment[g] != g
            and (g, assignment[g]) not in exclusions
            and (assignment[g], g) not in exclusions
            for g in ids
        )
        if valid:
            return assignment
    return None


def lock_event(db: Session, event: SecretSantaEvent) -> SecretSantaEvent:
    db.refresh(event, with_for_update=True)
    return event


def run_draw(db: Session, event: SecretSantaEvent) -> None:
    try:
        seed_participants(db, event, commit=False)
    except IntegrityError:
        db.rollback()
        raise SantaError(409, "Could not add everyone, please try again.")
    active = (
        db.query(SecretSantaParticipant)
        .filter(SecretSantaParticipant.event_id == event.id, SecretSantaParticipant.status == "in")
        .order_by(SecretSantaParticipant.id)
        .all()
    )
    if len(active) < 2:
        raise SantaError(400, "At least 2 members are required for a Secret Santa draw")
    by_id = {p.id: p for p in active}
    pairs = {
        (ex.participant_a_id, ex.participant_b_id)
        for ex in db.query(SecretSantaExclusion).filter(SecretSantaExclusion.event_id == event.id).all()
        if ex.participant_a_id is not None and ex.participant_b_id is not None
    }
    mapping = _generate_derangement(list(by_id), pairs)
    if mapping is None:
        raise SantaError(
            422, "Could not find a valid assignment with the current exclusions. Try removing some exclusions."
        )
    try:
        for giver_pid, receiver_pid in mapping.items():
            db.add(
                SecretSantaAssignment(
                    event_id=event.id,
                    giver_participant_id=giver_pid,
                    receiver_participant_id=receiver_pid,
                    giver_id=by_id[giver_pid].user_id,
                    receiver_id=by_id[receiver_pid].user_id,
                )
            )
        event.status = "drawn"
        db.commit()
    except IntegrityError:
        db.rollback()
        db.refresh(event)
        if event.status != "pending":
            raise SantaError(400, "Draw has already been performed")
        raise
    except Exception:
        db.rollback()
        raise


def deactivate_santa_shares(db: Session, event: SecretSantaEvent) -> None:
    db.query(GuestWishlistShare).filter(
        GuestWishlistShare.secret_santa_participant_id.in_(
            db.query(SecretSantaParticipant.id).filter(SecretSantaParticipant.event_id == event.id)
        )
    ).update({GuestWishlistShare.is_active: False}, synchronize_session="fetch")


def revoke_wishlist_shares(db: Session, event: SecretSantaEvent, wishlist_id: int | None) -> None:
    if wishlist_id is None:
        return
    ids = [p.id for p in event.participants]
    if not ids:
        return
    db.query(GuestWishlistShare).filter(
        GuestWishlistShare.secret_santa_participant_id.in_(ids),
        GuestWishlistShare.wishlist_id == wishlist_id,
    ).update({"is_active": False}, synchronize_session=False)


def christmas_deadline(year: int, timezone_name: str | None, now=None):
    """Close at the end of December 25 in the organiser's profile timezone."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    now = now or datetime.now(timezone.utc)
    try:
        tz = ZoneInfo(timezone_name or "UTC")
    except (ValueError, ZoneInfoNotFoundError):
        tz = ZoneInfo("UTC")
    if not (now.astimezone(tz).year <= year <= now.astimezone(tz).year + 10):
        raise SantaError(422, "Choose a Christmas year within the next ten years.")
    deadline = datetime(year, 12, 26, tzinfo=tz).astimezone(timezone.utc)
    if deadline <= now:
        raise SantaError(422, "That Christmas has already ended. Choose a future year.")
    return deadline, tz.key


def require_active(db: Session, event: SecretSantaEvent) -> SecretSantaEvent:
    event = lock_event(db, event)
    if event.status == "ended":
        raise SantaError(409, "This Secret Santa has ended.")
    return event


def end_event(db: Session, event: SecretSantaEvent, now=None) -> bool:
    """Idempotently close without deleting participants or assignments."""
    event = lock_event(db, event)
    if event.status == "ended":
        return False
    event.status = "ended"
    event.join_enabled = False
    event.ended_at = now or _now()
    deactivate_santa_shares(db, event)
    db.commit()
    return True


def close_due_events(db: Session, now=None) -> int:
    now = now or _now()
    events = db.query(SecretSantaEvent).filter(
        SecretSantaEvent.status.in_(("pending", "drawn", "complete")),
        SecretSantaEvent.auto_end_at.isnot(None),
        SecretSantaEvent.auto_end_at <= now,
    ).all()
    ended = 0
    for event in events:
        event = lock_event(db, event)
        deadline = event.auto_end_at
        if deadline is not None and deadline.tzinfo is None:
            from datetime import timezone
            deadline = deadline.replace(tzinfo=timezone.utc)
        if event.status != "ended" and deadline is not None and deadline <= now:
            ended += end_event(db, event, now)
        else:
            db.rollback()
    return ended
