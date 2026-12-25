import secrets

from app.models.group import Group, GroupMember, SecretSantaAssignment, SecretSantaEvent
from app.services.santa import seed_participants


def make_group(db, owner, members=()):
    group = Group(name=f"Group {secrets.token_hex(4)}", created_by=owner.id)
    db.add(group)
    db.commit()
    for user in [owner, *members]:
        db.add(GroupMember(group_id=group.id, user_id=user.id))
    db.commit()
    db.refresh(group)
    return group


def make_event(db, group, creator, **kw):
    kw.setdefault("name", "Secret Santa")
    kw.setdefault("status", "pending")
    kw.setdefault("join_token", secrets.token_urlsafe(24))
    event = SecretSantaEvent(group_id=group.id, created_by=creator.id, **kw)
    db.add(event)
    db.commit()
    db.refresh(event)
    seed_participants(db, event)
    return event


def add_assignment(db, event, giver_participant, receiver_participant):
    assignment = SecretSantaAssignment(
        event_id=event.id,
        giver_participant_id=giver_participant.id,
        receiver_participant_id=receiver_participant.id,
    )
    db.add(assignment)
    db.commit()
    return assignment
