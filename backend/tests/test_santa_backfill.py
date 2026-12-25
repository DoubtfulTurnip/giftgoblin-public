from sqlalchemy import func, select

from app.models.group import (
    Group,
    GroupMember,
    SecretSantaAssignment,
    SecretSantaEvent,
    SecretSantaExclusion,
    SecretSantaOptOut,
    SecretSantaParticipant,
)
from app.services.santa_backfill import backfill_participants
from tests.conftest import create_user


def _legacy_event(db):
    a = create_user(db, "a@example.com", "alice")
    b = create_user(db, "b@example.com", "bob")
    c = create_user(db, "c@example.com", "carol")
    d = create_user(db, "d@example.com", "dave")
    a.full_name = "Alice Smith"
    db.commit()

    group = Group(name="Family", created_by=a.id)
    db.add(group)
    db.commit()
    for u in (a, b, c):
        db.add(GroupMember(group_id=group.id, user_id=u.id))
    event = SecretSantaEvent(group_id=group.id, name="Xmas", created_by=a.id)
    db.add(event)
    db.commit()
    db.add(SecretSantaOptOut(event_id=event.id, user_id=c.id))
    db.add(SecretSantaAssignment(event_id=event.id, giver_id=a.id, receiver_id=b.id))
    db.add(SecretSantaAssignment(event_id=event.id, giver_id=d.id, receiver_id=a.id))
    db.add(SecretSantaExclusion(event_id=event.id, user_a_id=a.id, user_b_id=b.id))
    db.commit()
    return event, a, b, c, d


def _counts(db):
    return {
        "participants": db.scalar(select(func.count()).select_from(SecretSantaParticipant)),
        "assignments": db.scalar(select(func.count()).select_from(SecretSantaAssignment)),
        "exclusions": db.scalar(select(func.count()).select_from(SecretSantaExclusion)),
    }


def test_backfill_creates_participants_and_links(db_session):
    event, a, b, c, d = _legacy_event(db_session)

    backfill_participants(db_session.connection())
    db_session.expire_all()

    event = db_session.get(SecretSantaEvent, event.id)
    assert event.join_token is not None and len(event.join_token) == 32

    by_user = {p.user_id: p for p in db_session.query(SecretSantaParticipant).all()}
    assert set(by_user) == {a.id, b.id, c.id, d.id}
    assert by_user[a.id].display_name == "Alice Smith"
    assert by_user[a.id].name_key == "alice smith"
    assert by_user[b.id].display_name == "bob"
    assert by_user[a.id].status == "in"
    assert by_user[c.id].status == "opted_out"
    assert by_user[a.id].source == "member"
    assert by_user[d.id].source == "member"
    assert by_user[d.id].status == "in"

    first, second = db_session.query(SecretSantaAssignment).order_by(SecretSantaAssignment.id).all()
    assert first.giver_participant_id == by_user[a.id].id
    assert first.receiver_participant_id == by_user[b.id].id
    assert second.giver_participant_id == by_user[d.id].id
    assert second.receiver_participant_id == by_user[a.id].id

    excl = db_session.query(SecretSantaExclusion).one()
    assert excl.participant_a_id == by_user[a.id].id
    assert excl.participant_b_id == by_user[b.id].id


def test_backfill_is_idempotent(db_session):
    event, *_ = _legacy_event(db_session)

    backfill_participants(db_session.connection())
    db_session.expire_all()
    token = db_session.get(SecretSantaEvent, event.id).join_token
    before = _counts(db_session)

    backfill_participants(db_session.connection())
    db_session.expire_all()

    assert _counts(db_session) == before
    assert db_session.get(SecretSantaEvent, event.id).join_token == token


def test_backfill_suffixes_colliding_names(db_session):
    a = create_user(db_session, "a@example.com", "kevin")
    b = create_user(db_session, "b@example.com", "other")
    b.full_name = "Kevin "
    db_session.commit()
    group = Group(name="G", created_by=a.id)
    db_session.add(group)
    db_session.commit()
    for u in (a, b):
        db_session.add(GroupMember(group_id=group.id, user_id=u.id))
    event = SecretSantaEvent(group_id=group.id, created_by=a.id)
    db_session.add(event)
    db_session.commit()

    backfill_participants(db_session.connection())
    db_session.expire_all()

    keys = sorted(p.name_key for p in db_session.query(SecretSantaParticipant).all())
    assert keys == ["kevin", "kevin 2"]
