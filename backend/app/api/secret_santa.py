import secrets
from datetime import datetime
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
import hashlib
import logging
from typing import Literal, Optional
from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import get_current_user
from app.models.user import User
from app.models.group import Group, GroupMember, SecretSantaEvent, SecretSantaAssignment, SecretSantaExclusion, SecretSantaParticipant
from app.services import santa, santa_mail
from app.services.santa import SantaError

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_group_or_404(db: Session, group_id: int) -> Group:
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return group


def _get_event_or_404(db: Session, event_id: int) -> SecretSantaEvent:
    event = db.query(SecretSantaEvent).filter(SecretSantaEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Secret Santa event not found")
    return event


def _assert_member(db: Session, group_id: int, user_id: int):
    member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if not member:
        raise HTTPException(status_code=403, detail="You are not a member of this group")


@router.post("/{group_id}/secret-santa")
async def create_secret_santa(
    group_id: int,
    name: str = Form("Secret Santa"),
    budget: Optional[float] = Form(None),
    currency: Optional[str] = Form(None),
    draw_date: Optional[datetime] = Form(None),
    description: Optional[str] = Form(None),
    auto_end_year: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a Secret Santa event for a group. Group creator only."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can create a Secret Santa event")

    try:
        deadline, end_tz = santa.christmas_deadline(auto_end_year, current_user.timezone) if auto_end_year is not None else (None, None)
    except SantaError as exc:
        _raise(exc)
    event = SecretSantaEvent(
        auto_end_at=deadline,
        auto_end_timezone=end_tz,
        group_id=group_id,
        name=name,
        budget=budget,
        currency=currency or current_user.preferred_currency or "USD",
        draw_date=draw_date,
        description=(description or "").strip() or None,
        join_token=secrets.token_urlsafe(24),
        status="pending",
        created_by=current_user.id,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    try:
        santa.seed_participants(db, event)
    except SantaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    return {
        "id": event.id,
        "name": event.name,
        "budget": event.budget,
        "currency": event.currency,
        "status": event.status,
        "auto_end_at": event.auto_end_at,
        "auto_end_timezone": event.auto_end_timezone,
        "ended_at": event.ended_at,
        "created_at": event.created_at,
    }


@router.get("/{group_id}/secret-santa")
async def list_secret_santas(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List Secret Santa events for a group."""
    _get_group_or_404(db, group_id)
    _assert_member(db, group_id, current_user.id)

    events = db.query(SecretSantaEvent).filter(SecretSantaEvent.group_id == group_id).all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "budget": e.budget,
            "currency": e.currency,
            "status": e.status,
            "ended_at": e.ended_at,
            "draw_date": e.draw_date,
            "created_at": e.created_at,
        }
        for e in events
    ]


def _seed(db: Session, event: SecretSantaEvent) -> None:
    try:
        santa.seed_participants(db, event)
    except SantaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


def _public_username(p: SecretSantaParticipant) -> str:
    return p.user.username if p.source == "member" else p.display_name


def _resolve_side(
    db: Session, event: SecretSantaEvent, user_id: Optional[int], participant_id: Optional[int]
) -> SecretSantaParticipant:
    if participant_id is not None:
        p = db.query(SecretSantaParticipant).filter(
            SecretSantaParticipant.id == participant_id,
            SecretSantaParticipant.event_id == event.id,
        ).first()
    elif user_id is not None:
        p = db.query(SecretSantaParticipant).filter(
            SecretSantaParticipant.user_id == user_id,
            SecretSantaParticipant.event_id == event.id,
        ).first()
    else:
        raise HTTPException(status_code=422, detail="Choose two people for the exclusion")
    if p is None or p.status == "removed":
        raise HTTPException(status_code=404, detail="Participant not found")
    return p


@router.get("/{group_id}/secret-santa/{event_id}")
async def get_secret_santa(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get event details (budget, status, participant count). Does NOT reveal assignments."""
    _get_group_or_404(db, group_id)
    _assert_member(db, group_id, current_user.id)
    event = santa.lock_event(db, _event_in_group(db, group_id, event_id))
    if event.status == "pending":
        _seed(db, event)
        db.refresh(event)

    group = _get_group_or_404(db, group_id)
    is_creator = group.created_by == current_user.id

    exclusions = []
    if is_creator:
        exclusions = [
            {
                "id": ex.id,
                "user_a": {"id": ex.participant_a.user.id, "username": _public_username(ex.participant_a)},
                "user_b": {"id": ex.participant_b.user.id, "username": _public_username(ex.participant_b)},
            }
            for ex in event.exclusions
            if ex.participant_a is not None and ex.participant_a.user is not None
            and ex.participant_b is not None and ex.participant_b.user is not None
        ]

    mine = santa.participant_for_user(db, event, current_user)
    opted_out = mine is not None and mine.status == "opted_out"
    opt_out_count = sum(1 for p in event.participants if p.status == "opted_out")

    return {
        "id": event.id,
        "name": event.name,
        "budget": event.budget,
        "currency": event.currency,
        "status": event.status,
        "auto_end_at": event.auto_end_at,
        "auto_end_timezone": event.auto_end_timezone,
        "ended_at": event.ended_at,
        "draw_date": event.draw_date,
        "participant_count": sum(1 for p in event.participants if p.status == "in"),
        "is_creator": is_creator,
        "exclusions": exclusions,
        "opted_out": opted_out,
        "opt_out_count": opt_out_count,
        "created_at": event.created_at,
    }


@router.post("/{group_id}/secret-santa/{event_id}/exclusions")
async def add_exclusion(
    group_id: int,
    event_id: int,
    user_a_id: Optional[int] = Form(None),
    user_b_id: Optional[int] = Form(None),
    participant_a_id: Optional[int] = Form(None),
    participant_b_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add an exclusion pair: these two people will not be assigned to each other."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can manage exclusions")
    event = _writable_creator_event(db, group_id, event_id, current_user)
    if event.status != "pending":
        raise HTTPException(status_code=400, detail="Cannot modify exclusions after the draw")

    _seed(db, event)
    event = _writable_creator_event(db, group_id, event_id, current_user)
    if event.status != "pending":
        raise HTTPException(status_code=400, detail="Cannot modify exclusions after the draw")
    active_count = sum(1 for p in event.participants if p.status == "in")
    if active_count <= 2:
        raise HTTPException(status_code=400, detail="Exclusions require at least 3 active participants")

    a = _resolve_side(db, event, user_a_id, participant_a_id)
    b = _resolve_side(db, event, user_b_id, participant_b_id)
    if a.id == b.id:
        raise HTTPException(status_code=400, detail="Choose two different people")
    duplicate = db.query(SecretSantaExclusion).filter(
        SecretSantaExclusion.event_id == event.id,
        ((SecretSantaExclusion.participant_a_id == a.id) & (SecretSantaExclusion.participant_b_id == b.id))
        | ((SecretSantaExclusion.participant_a_id == b.id) & (SecretSantaExclusion.participant_b_id == a.id)),
    ).first()
    if duplicate:
        raise HTTPException(status_code=400, detail="That exclusion already exists")

    exclusion = SecretSantaExclusion(
        event_id=event.id,
        participant_a_id=a.id,
        participant_b_id=b.id,
        user_a_id=a.user_id,
        user_b_id=b.user_id,
    )
    db.add(exclusion)
    db.commit()
    db.refresh(exclusion)

    return {
        "id": exclusion.id,
        "user_a_id": a.user_id,
        "user_b_id": b.user_id,
        "participant_a_id": a.id,
        "participant_b_id": b.id,
    }


@router.delete("/{group_id}/secret-santa/{event_id}/exclusions/{exclusion_id}")
async def remove_exclusion(
    group_id: int,
    event_id: int,
    exclusion_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove an exclusion pair."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can manage exclusions")

    event = _writable_creator_event(db, group_id, event_id, current_user)
    if event.status != "pending":
        raise HTTPException(status_code=400, detail="Cannot modify exclusions after the draw")
    excl = db.query(SecretSantaExclusion).filter(
        SecretSantaExclusion.id == exclusion_id,
        SecretSantaExclusion.event_id == event_id
    ).first()
    if not excl:
        raise HTTPException(status_code=404, detail="Exclusion not found")

    db.delete(excl)
    db.commit()
    return {"message": "Exclusion removed"}


@router.post("/{group_id}/secret-santa/{event_id}/draw")
async def draw_secret_santa(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Trigger the random Secret Santa draw. Creator only; fails if already drawn."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can trigger the draw")

    # Lock the row to prevent concurrent draws producing duplicate assignments
    event = santa.lock_event(db, _event_in_group(db, group_id, event_id))
    if event.status != "pending":
        raise HTTPException(status_code=400, detail="Draw has already been performed")

    try:
        santa.run_draw(db, event)
    except SantaError as exc:
        db.rollback()
        _raise(exc)

    # Award Secret Santa achievement to all account participants
    try:
        from app.services.achievement_service import check_secret_santa_achievement
        for a in event.assignments:
            if a.giver_id is not None:
                check_secret_santa_achievement(db, a.giver_id)
    except Exception:
        pass

    try:
        santa_mail.send_draw_done(db, event)
    except Exception:
        logger.exception("Draw-done emails failed for event %s", event.id)

    return {"message": "Draw complete! Each participant can now see who they're buying for. Emails have been sent."}


@router.get("/{group_id}/secret-santa/{event_id}/my-assignment")
async def get_my_assignment(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get the current user's Secret Santa assignment (who they're buying for)."""
    _get_group_or_404(db, group_id)
    _assert_member(db, group_id, current_user.id)
    event = _event_in_group(db, group_id, event_id)

    if event.status == "ended":
        return {"assigned": False, "message": "This Secret Santa has ended"}
    if event.status == "pending":
        raise HTTPException(status_code=400, detail="The draw has not been performed yet")

    participant = santa.participant_for_user(db, event, current_user)
    assignment = None
    if participant is not None and participant.status == "in":
        assignment = db.query(SecretSantaAssignment).filter(
            SecretSantaAssignment.event_id == event_id,
            SecretSantaAssignment.giver_participant_id == participant.id,
        ).first()

    if assignment is None or assignment.receiver_participant is None:
        return {"assigned": False, "message": "You are not part of this draw"}

    if participant.pin_hash:
        return {"assigned": True, "locked": True}

    receiver = assignment.receiver_participant
    user = receiver.user if receiver.source == "member" else None
    return {
        "assigned": True,
        "receiver": {
            "id": user.id if user is not None else None,
            "username": user.username if user is not None else receiver.display_name,
            "full_name": user.full_name if user is not None else receiver.display_name,
        },
        "budget": event.budget,
        "currency": event.currency,
    }


def _set_own_status(db: Session, group_id: int, event_id: int, user: User, current: str, new: str, error: str) -> None:
    _get_group_or_404(db, group_id)
    _assert_member(db, group_id, user.id)
    event = santa.lock_event(db, _event_in_group(db, group_id, event_id))
    if event.status != "pending":
        db.rollback()
        raise HTTPException(status_code=400, detail=error)
    _seed(db, event)
    participant = santa.participant_for_user(db, event, user)
    if participant is None or participant.status == "removed":
        raise HTTPException(status_code=404, detail="Participant not found")
    if participant.status == current:
        participant.status = new
        db.commit()


@router.post("/{group_id}/secret-santa/{event_id}/opt-out")
async def opt_out(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Opt out of a pending Secret Santa event."""
    _set_own_status(db, group_id, event_id, current_user, "in", "opted_out", "Cannot opt out after the draw")
    return {"opted_out": True}


@router.delete("/{group_id}/secret-santa/{event_id}/opt-out")
async def opt_back_in(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Opt back in to a pending Secret Santa event."""
    _set_own_status(
        db, group_id, event_id, current_user, "opted_out", "in", "Cannot change opt-out after the draw"
    )
    return {"opted_out": False}


def _delete_key(request: Request) -> str:
    auth = request.headers.get("authorization") or "none"
    return f"santa-delete:{hashlib.sha256(auth.encode()).hexdigest()}"


@router.delete("/{group_id}/secret-santa/{event_id}")
@limiter.shared_limit("10/hour", scope="santa_delete", key_func=_delete_key)
async def cancel_secret_santa(
    request: Request,
    group_id: int,
    event_id: int,
    notify: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a Secret Santa event at any stage. Creator only; optionally email everyone."""
    event = santa.lock_event(db, _creator_event(db, group_id, event_id, current_user))

    messages = []
    if notify and event.status != 'ended':
        try:
            messages = santa_mail.build_cancellation_messages(db, event)
        except Exception:
            logger.exception("Could not build Secret Santa cancellation emails")

    santa.deactivate_santa_shares(db, event)
    db.delete(event)
    db.commit()

    if messages:
        try:
            santa_mail.send_cancellations(messages)
        except Exception:
            logger.exception("Could not send Secret Santa cancellation emails")
    return {"message": "Event deleted"}


def _raise(exc: SantaError):
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


def _creator_event(db: Session, group_id: int, event_id: int, user: User) -> SecretSantaEvent:
    group = _get_group_or_404(db, group_id)
    if group.created_by != user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can manage this Secret Santa")
    return _event_in_group(db, group_id, event_id)



def _writable_creator_event(db: Session, group_id: int, event_id: int, user: User) -> SecretSantaEvent:
    event = _creator_event(db, group_id, event_id, user)
    try:
        return santa.require_active(db, event)
    except SantaError as exc:
        _raise(exc)


@router.post("/{group_id}/secret-santa/{event_id}/end")
async def end_secret_santa(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """End an event without erasing its history or revealing assignments."""
    event = _creator_event(db, group_id, event_id, current_user)
    santa.end_event(db, event)
    return _event_summary(event)


def _event_in_group(db: Session, group_id: int, event_id: int) -> SecretSantaEvent:
    event = _get_event_or_404(db, event_id)
    if event.group_id != group_id:
        raise HTTPException(status_code=404, detail="Secret Santa event not found")
    return event


def _participant_or_404(db: Session, event: SecretSantaEvent, pid: int) -> SecretSantaParticipant:
    p = db.query(SecretSantaParticipant).filter(
        SecretSantaParticipant.id == pid,
        SecretSantaParticipant.event_id == event.id,
        SecretSantaParticipant.status != "removed",
    ).first()
    if p is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    return p


def _personal_path(token: str) -> dict:
    return {"personal_path": f"/santa/me/{token}"}


def _event_summary(event: SecretSantaEvent) -> dict:
    return {
        "id": event.id,
        "name": event.name,
        "budget": event.budget,
        "currency": event.currency,
        "status": event.status,
        "auto_end_at": event.auto_end_at,
        "auto_end_timezone": event.auto_end_timezone,
        "ended_at": event.ended_at,
        "draw_date": event.draw_date,
        "description": event.description,
    }


class EventUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    budget: Optional[float] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    draw_date: Optional[datetime] = None
    description: Optional[str] = Field(None, max_length=5000)
    auto_end_year: Optional[int] = None

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v):
        if v is not None and not v.strip():
            raise ValueError("Name cannot be blank")
        return v


class ParticipantIn(BaseModel):
    display_name: str = Field("", max_length=200)
    email: santa.OptionalEmail = None


class ParticipantUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=200)
    email: santa.OptionalEmail = None


class JoinLinkUpdate(BaseModel):
    join_enabled: bool


@router.get("/{group_id}/secret-santa/{event_id}/overview")
async def organiser_overview(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Organiser view: who has joined and how far along they are. Never contains assignments."""
    event = _creator_event(db, group_id, event_id, current_user)
    live = sorted((p for p in event.participants if p.status != "removed"), key=lambda p: p.id)
    linked_ids = [p.user_id for p in live if p.user_id is not None]
    member_names = {}
    if linked_ids:
        member_names = {
            m.user_id: m.user.username
            for m in db.query(GroupMember).filter(
                GroupMember.group_id == group_id, GroupMember.user_id.in_(linked_ids)
            )
            if m.user is not None
        }
    return {
        "event": _event_summary(event),
        "join_path": f"/santa/join/{event.join_token}" if event.join_token and event.status != "ended" else None,
        "join_enabled": bool(event.join_enabled),
        "participants": [
            {
                "id": p.id,
                "display_name": p.display_name,
                "source": p.source,
                "status": p.status,
                "opened": p.last_seen_at is not None,
                "revealed": p.revealed_at is not None,
                "has_email": bool(p.email),
                "has_account": p.user_id is not None,
                "email": p.email or None,
                "account": None if p.user_id is None else {"username": member_names.get(p.user_id)},
            }
            for p in live
        ],
        "exclusions": [
            {
                "id": ex.id,
                "a": {"id": ex.participant_a.id, "display_name": ex.participant_a.display_name},
                "b": {"id": ex.participant_b.id, "display_name": ex.participant_b.display_name},
            }
            for ex in event.exclusions
            if ex.participant_a is not None and ex.participant_b is not None
        ],
        "progress": santa.progress(event),
        "notify_count": 0 if event.status == "ended" else len(santa_mail.notifiable(event)),
    }


@router.post("/{group_id}/secret-santa/{event_id}/link-accounts")
@limiter.limit("10/minute")
async def link_accounts(
    request: Request,
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    candidates = [p for p in event.participants if p.email and p.status != "removed" and p.user_id is None]
    linked = sum(1 for p in candidates if santa.link_account_by_email(db, p))
    return {"linked": linked}


@router.patch("/{group_id}/secret-santa/{event_id}")
async def update_secret_santa(
    group_id: int,
    event_id: int,
    body: EventUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    fields = body.model_fields_set
    if "auto_end_year" in fields:
        try:
            event.auto_end_at, event.auto_end_timezone = (
                santa.christmas_deadline(body.auto_end_year, current_user.timezone)
                if body.auto_end_year is not None else (None, None)
            )
        except SantaError as exc:
            _raise(exc)
    if "name" in fields:
        if body.name is None:
            raise HTTPException(status_code=422, detail="Name cannot be blank")
        event.name = body.name.strip()
    if "budget" in fields:
        event.budget = body.budget
    if "currency" in fields:
        event.currency = body.currency.upper() if body.currency else None
    if "draw_date" in fields:
        event.draw_date = body.draw_date
    if "description" in fields:
        event.description = (body.description or "").strip() or None
    db.commit()
    db.refresh(event)
    return _event_summary(event)


@router.post("/{group_id}/secret-santa/{event_id}/participants")
async def add_participant(
    group_id: int,
    event_id: int,
    body: ParticipantIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    try:
        participant, token = santa.join_as_guest(
            db, event, body.display_name, body.email, None, None, source="organiser"
        )
    except SantaError as exc:
        _raise(exc)
    return {"id": participant.id, "display_name": participant.display_name, **_personal_path(token)}


@router.patch("/{group_id}/secret-santa/{event_id}/participants/{participant_id}")
async def update_participant(
    group_id: int,
    event_id: int,
    participant_id: int,
    body: ParticipantUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    p = _participant_or_404(db, event, participant_id)
    try:
        santa.update_participant(
            db, p, body.display_name, body.email, set_email="email" in body.model_fields_set
        )
    except SantaError as exc:
        _raise(exc)
    return {"id": p.id, "display_name": p.display_name, "has_email": bool(p.email)}


@router.delete("/{group_id}/secret-santa/{event_id}/participants/{participant_id}")
async def remove_participant(
    group_id: int,
    event_id: int,
    participant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    if event.status != "pending":
        raise HTTPException(status_code=400, detail="Cannot remove people after the draw")
    p = _participant_or_404(db, event, participant_id)
    db.query(SecretSantaExclusion).filter(
        SecretSantaExclusion.event_id == event.id,
        (SecretSantaExclusion.participant_a_id == p.id) | (SecretSantaExclusion.participant_b_id == p.id),
    ).delete(synchronize_session=False)
    if p.source == "member":
        p.status = "removed"
        p.token_hash = None
    else:
        db.delete(p)
    db.commit()
    return {"message": "Participant removed"}


@router.post("/{group_id}/secret-santa/{event_id}/participants/{participant_id}/regenerate-link")
async def regenerate_participant_link(
    group_id: int,
    event_id: int,
    participant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    p = _participant_or_404(db, event, participant_id)
    return _personal_path(santa.regenerate_token(db, p))


@router.post("/{group_id}/secret-santa/{event_id}/participants/{participant_id}/email-link")
async def email_participant_link(
    group_id: int,
    event_id: int,
    participant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    p = _participant_or_404(db, event, participant_id)
    if p.user_id is not None or p.source == "member":
        raise HTTPException(status_code=400, detail="This person signs in with their GiftGoblin account.")
    if not p.email:
        raise HTTPException(status_code=400, detail="Add an email address for this person first.")
    if not santa_mail.email_enabled():
        raise HTTPException(status_code=503, detail="Email is not set up on this site.")
    token = santa.regenerate_token(db, p)
    santa_mail.send_personal_link(p, token)
    return {"sent": True}


@router.post("/{group_id}/secret-santa/{event_id}/join-link/rotate")
async def rotate_join_link(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    event.join_token = secrets.token_urlsafe(24)
    db.commit()
    return {"join_path": f"/santa/join/{event.join_token}", "join_enabled": bool(event.join_enabled)}


@router.patch("/{group_id}/secret-santa/{event_id}/join-link")
async def set_join_enabled(
    group_id: int,
    event_id: int,
    body: JoinLinkUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    event.join_enabled = body.join_enabled
    db.commit()
    return {"join_path": f"/santa/join/{event.join_token}", "join_enabled": bool(event.join_enabled)}


@router.post("/{group_id}/secret-santa/{event_id}/my-link")
async def my_link(
    group_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Issue a fresh personal link for the calling group member."""
    _get_group_or_404(db, group_id)
    _assert_member(db, group_id, current_user.id)
    event = _event_in_group(db, group_id, event_id)
    try:
        santa.require_active(db, event)
        participant = santa.join_as_user(db, event, current_user)
        if participant.status == "removed":
            raise SantaError(403, "You have been removed from this Secret Santa.")
        token = santa.regenerate_token(db, participant)
    except SantaError as exc:
        _raise(exc)
    return _personal_path(token)


class NudgeIn(BaseModel):
    kind: Literal["not_opened", "gift_reminder", "draw_done"]


def _path_int(value) -> int | str:
    try:
        return int(value)
    except (TypeError, ValueError):
        return "x"


def _nudge_key(request: Request) -> str:
    params = request.path_params
    auth = request.headers.get("authorization") or "none"
    who = hashlib.sha256(auth.encode()).hexdigest()
    return f"nudge:{who}:{_path_int(params.get('group_id'))}:{_path_int(params.get('event_id'))}"


@router.post("/{group_id}/secret-santa/{event_id}/nudge")
@limiter.shared_limit("5/hour", scope="nudge", key_func=_nudge_key)
async def nudge_participants(
    request: Request,
    group_id: int,
    event_id: int,
    body: NudgeIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = _writable_creator_event(db, group_id, event_id, current_user)
    try:
        return santa_mail.send_nudges(db, event, body.kind)
    except SantaError as exc:
        _raise(exc)
