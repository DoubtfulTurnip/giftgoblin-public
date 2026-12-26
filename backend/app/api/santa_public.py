import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import get_optional_current_user
from app.models.group import SecretSantaAssignment, SecretSantaEvent, SecretSantaParticipant
from app.models.user import User
from app.models.wishlist import WishList
from app.services import santa, santa_mail
from app.services.santa import SantaError

logger = logging.getLogger(__name__)

router = APIRouter()

def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Not found")


class About(BaseModel):
    likes: Optional[str] = Field(None, max_length=2000)
    dislikes: Optional[str] = Field(None, max_length=2000)
    notes: Optional[str] = Field(None, max_length=2000)


class JoinIn(BaseModel):
    display_name: str = Field("", max_length=200)
    email: santa.OptionalEmail = None
    about: Optional[About] = None
    pin: Optional[str] = Field(None, max_length=16)
    as_account: bool = False


class PinIn(BaseModel):
    pin: Optional[str] = Field(None, max_length=16)


class PinSet(BaseModel):
    pin: Optional[str] = Field(None, max_length=16)
    current_pin: Optional[str] = Field(None, max_length=16)


class MeUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=200)
    email: santa.OptionalEmail = None
    email_nudges: Optional[bool] = None
    about: Optional[About] = None
    wishlist_id: Optional[int] = None
    wishlist_ids: Optional[list[int]] = Field(None, max_length=100)


def _raise(exc: SantaError):
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


def _event_by_join_token(db: Session, join_token: str) -> SecretSantaEvent:
    event = db.query(SecretSantaEvent).filter(SecretSantaEvent.join_token == join_token).first()
    if event is None:
        raise _not_found()
    return event


def _me(token: str, db: Session = Depends(get_db)) -> SecretSantaParticipant:
    try:
        return santa.participant_for_token(db, token)
    except SantaError as exc:
        _raise(exc)


def _organiser_name(event: SecretSantaEvent) -> Optional[str]:
    user = event.creator
    if user is None:
        return None
    return (user.full_name or "").strip() or user.username


def _assignment_for(db: Session, p: SecretSantaParticipant) -> Optional[SecretSantaAssignment]:
    return (
        db.query(SecretSantaAssignment)
        .filter(
            SecretSantaAssignment.event_id == p.event_id,
            SecretSantaAssignment.giver_participant_id == p.id,
        )
        .first()
    )


@router.get("/join/{join_token}")
def join_info(join_token: str, db: Session = Depends(get_db)):
    event = _event_by_join_token(db, join_token)
    joined = sum(1 for p in event.participants if p.status == "in")
    return {
        "id": event.id,
        "status": event.status,
        "name": event.name,
        "organiser_name": _organiser_name(event),
        "budget": event.budget,
        "currency": event.currency,
        "draw_date": event.draw_date,
        "description": event.description,
        "joined_count": joined,
        "join_open": event.status == "pending" and bool(event.join_enabled),
    }


@router.post("/join/{join_token}")
@limiter.limit("10/minute")
def join(
    request: Request,
    join_token: str,
    body: JoinIn,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    event = _event_by_join_token(db, join_token)
    try:
        if body.as_account:
            if current_user is None:
                raise HTTPException(status_code=401, detail="Please sign in to join with your account.")
            if event.status != "pending" or not event.join_enabled:
                raise SantaError(409, "This Secret Santa is not accepting new people.")
            participant = santa.join_as_user(db, event, current_user)
            if participant.token_hash:
                raise SantaError(
                    409,
                    "You have already joined. Open your personal link, or ask the organiser for a new one.",
                )
            token = santa.regenerate_token(db, participant)
        else:
            if current_user is not None and (body.email or "").strip():
                raise SantaError(400, "You are signed in, so your account email is used. Join with your account instead.")
            participant, token = santa.join_as_guest(
                db,
                event,
                body.display_name,
                body.email,
                body.about.model_dump() if body.about else None,
                body.pin,
            )
    except SantaError as exc:
        _raise(exc)
    try:
        santa_mail.send_join_confirmation(participant)
    except Exception:
        logger.exception("Join confirmation email failed")
    return {
        "token": token,
        "personal_path": f"/santa/me/{token}",
        "display_name": participant.display_name,
    }


@router.get("/me/{token}")
def get_me(
    db: Session = Depends(get_db),
    p: SecretSantaParticipant = Depends(_me),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    owns_account = p.user_id is not None and current_user is not None and current_user.id == p.user_id
    event = p.event
    assignment = _assignment_for(db, p)
    if event.status in ("pending", "ended") or assignment is None:
        state = "none"
    else:
        state = "locked" if p.pin_hash else "hidden"
    roster = [
        {"display_name": o.display_name, "status": o.status}
        for o in sorted(event.participants, key=lambda x: x.id)
        if o.status != "removed"
    ]
    return {
        "event": {
            "id": event.id,
            "name": event.name,
            "status": event.status,
            "budget": event.budget,
            "currency": event.currency,
            "draw_date": event.draw_date,
            "description": event.description,
            "organiser_name": _organiser_name(event),
        },
        "me": {
            "display_name": p.display_name,
            "email": p.email,
            "email_nudges": p.email_nudges,
            "has_pin": bool(p.pin_hash),
            "about": {"likes": p.about_likes, "dislikes": p.about_dislikes, "notes": p.about_notes},
            "link_saved": p.link_saved_at is not None,
            "is_account": p.user_id is not None,
            "email_locked": p.source == "member",
            "can_share_wishlist": owns_account,
            "wishlist_id": p.wishlist_id if owns_account else None,
            "wishlist_ids": p.wishlist_ids if owns_account else [],
            "status": p.status,
        },
        "roster": roster,
        "progress": santa.progress(event),
        "assignment": {"state": state},
    }


@router.patch("/me/{token}")
def update_me(
    body: MeUpdate,
    db: Session = Depends(get_db),
    p: SecretSantaParticipant = Depends(_me),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    _require_active(db, p)
    sent = body.model_fields_set
    if "email" in sent and p.source == "member":
        raise HTTPException(status_code=403, detail="This page uses your account email, so it cannot be changed here.")
    if "wishlist_ids" in sent or "wishlist_id" in sent:
        if "wishlist_ids" in sent:
            wanted = list(dict.fromkeys(body.wishlist_ids or []))
        else:
            wanted = [] if body.wishlist_id is None else [body.wishlist_id]
        if wanted:
            if p.user_id is None:
                raise HTTPException(status_code=403, detail="Only account holders can share a wishlist.")
            if current_user is None or current_user.id != p.user_id:
                raise HTTPException(
                    status_code=403, detail="Sign in with the GiftGoblin account this page is linked to, to share a wishlist."
                )
            owned = {
                row.id
                for row in db.query(WishList.id).filter(WishList.id.in_(wanted), WishList.owner_id == p.user_id)
            }
            if len(owned) != len(wanted):
                raise _not_found()
        if set(wanted) != set(p.wishlist_ids):
            santa.set_shared_wishlists(db, p, wanted)
    if body.display_name is not None:
        name = santa._clean_name(body.display_name)
        if not name:
            raise HTTPException(status_code=422, detail="Please enter your name.")
        if len(name) > santa.MAX_NAME_LENGTH:
            raise HTTPException(
                status_code=422, detail=f"Name must be {santa.MAX_NAME_LENGTH} characters or fewer."
            )
        key = santa.normalise_name(name)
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
            db.rollback()
            _raise(santa._name_clash(name))
        p.display_name = name
        p.name_key = key
    if "email" in sent:
        p.email = (body.email or "").strip()[:255] or None
    if body.email_nudges is not None:
        p.email_nudges = body.email_nudges
    before_about = (p.about_likes or "", p.about_dislikes or "", p.about_notes or "")
    if body.about is not None:
        about = body.about.model_fields_set
        if "likes" in about:
            p.about_likes = body.about.likes
        if "dislikes" in about:
            p.about_dislikes = body.about.dislikes
        if "notes" in about:
            p.about_notes = body.about.notes
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _raise(santa._name_clash(body.display_name or ""))
    if "email" in sent:
        santa.link_account_by_email(db, p)
    if body.about is not None and before_about != (p.about_likes or "", p.about_dislikes or "", p.about_notes or ""):
        try:
            santa_mail.notify_about_updated(db, p)
        except Exception:
            db.rollback()
            logger.exception("Could not tell a Santa that their giftee updated About me")
    return {"ok": True, "display_name": p.display_name}


@router.put("/me/{token}/pin")
def put_pin(body: PinSet, db: Session = Depends(get_db), p: SecretSantaParticipant = Depends(_me)):
    _require_active(db, p)
    try:
        if p.pin_hash:
            if not body.current_pin:
                raise SantaError(403, "Enter your current PIN to change it.")
            santa.verify_pin(db, p, body.current_pin)
        santa.set_pin(db, p, body.pin)
    except SantaError as exc:
        _raise(exc)
    return {"has_pin": True}


@router.delete("/me/{token}/pin")
def delete_pin(
    body: Optional[PinIn] = Body(None),
    db: Session = Depends(get_db),
    p: SecretSantaParticipant = Depends(_me),
):
    _require_active(db, p)
    try:
        santa.clear_pin(db, p, body.pin if body else None)
    except SantaError as exc:
        _raise(exc)
    return {"has_pin": False}


@router.post("/me/{token}/reveal")
@limiter.limit("10/minute")
def reveal(
    request: Request,
    token: str,
    body: Optional[PinIn] = Body(None),
    db: Session = Depends(get_db),
):
    p = _me(token, db)
    try:
        return santa.reveal(db, p, body.pin if body else None)
    except SantaError as exc:
        _raise(exc)


def _require_active(db: Session, p: SecretSantaParticipant):
    try:
        santa.require_active(db, p.event)
    except SantaError as exc:
        _raise(exc)


def _require_pending(db: Session, p: SecretSantaParticipant):
    event = santa.lock_event(db, p.event)
    if event.status != "pending":
        db.rollback()
        raise HTTPException(status_code=400, detail="The draw has already happened.")


@router.post("/me/{token}/opt-out")
def opt_out(db: Session = Depends(get_db), p: SecretSantaParticipant = Depends(_me)):
    _require_pending(db, p)
    p.status = "opted_out"
    db.commit()
    return {"status": p.status}


@router.post("/me/{token}/opt-in")
def opt_in(db: Session = Depends(get_db), p: SecretSantaParticipant = Depends(_me)):
    _require_pending(db, p)
    p.status = "in"
    db.commit()
    return {"status": p.status}


@router.post("/me/{token}/link-saved")
def link_saved(db: Session = Depends(get_db), p: SecretSantaParticipant = Depends(_me)):
    _require_active(db, p)
    p.link_saved_at = datetime.now(timezone.utc)
    db.commit()
    return {"link_saved": True}


def _email_link_key(request: Request) -> str:
    return "email-link:" + santa.hash_token(request.path_params.get("token", ""))


@router.post("/me/{token}/email-link")
@limiter.limit("3/hour", key_func=_email_link_key)
def email_link(request: Request, token: str, db: Session = Depends(get_db), p: SecretSantaParticipant = Depends(_me)):
    _require_active(db, p)
    if not p.email:
        raise HTTPException(status_code=400, detail="Add an email address first.")
    if not santa_mail.email_enabled():
        raise HTTPException(status_code=503, detail="Email is not set up on this site.")
    santa_mail.send_personal_link(p, token)
    return {"sent": True}
