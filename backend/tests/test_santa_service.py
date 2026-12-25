from datetime import datetime, timedelta, timezone

import pytest

from app.models.group import SecretSantaParticipant
from app.models.wishlist import GuestWishlistShare
from app.services import santa
from app.services.santa import SantaError
from tests.conftest import create_user, create_wishlist
from tests.santa_helpers import add_assignment, make_event, make_group


@pytest.fixture
def event(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    member = create_user(db_session, "m@example.com", "member")
    group = make_group(db_session, owner, [member])
    return make_event(db_session, group, owner)


def guest(db, event, name="Kevin", email=None, pin=None):
    return santa.join_as_guest(db, event, name, email, None, pin)


def test_normalise_name():
    assert santa.normalise_name("  Kevin   B ") == "kevin b"


def test_seed_participants_idempotent_and_skips_removed(db_session, event):
    assert len(event.participants) == 2
    santa.seed_participants(db_session, event)
    assert len(event.participants) == 2
    removed = event.participants[0]
    removed.status = "removed"
    db_session.commit()
    santa.seed_participants(db_session, event)
    assert len(event.participants) == 2
    assert removed.status == "removed"


def test_join_as_guest_returns_token_and_stores_hash(db_session, event):
    p, token = guest(db_session, event, email="k@example.com")
    assert p.source == "guest"
    assert p.token_hash == santa.hash_token(token) != token
    assert santa.participant_for_token(db_session, token).id == p.id


def test_duplicate_name_ignores_case_and_spacing(db_session, event):
    guest(db_session, event, "Kevin")
    with pytest.raises(SantaError) as exc:
        guest(db_session, event, "  kevin ")
    assert exc.value.status_code == 409
    assert "surname" in exc.value.detail
    with pytest.raises(SantaError):
        guest(db_session, event, "KEVIN")
    guest(db_session, event, "Kevin B")


def test_name_clashes_with_member_name(db_session, event):
    with pytest.raises(SantaError) as exc:
        guest(db_session, event, "Member")
    assert exc.value.status_code == 409


def test_same_email_allowed_for_two_guests(db_session, event):
    guest(db_session, event, "Kevin", email="family@example.com")
    guest(db_session, event, "Sue", email="family@example.com")


def test_name_validation(db_session, event):
    for bad in ("   ", "x" * 101):
        with pytest.raises(SantaError) as exc:
            guest(db_session, event, bad)
        assert exc.value.status_code == 422
    guest(db_session, event, "  " + "y" * 100 + "  ")


def test_participant_cap(db_session, event):
    for i in range(98):
        guest(db_session, event, f"Guest {i}")
    assert len(event.participants) == 100
    with pytest.raises(SantaError) as exc:
        guest(db_session, event, "One too many")
    assert exc.value.status_code == 409


def test_join_closed(db_session, event):
    event.join_enabled = False
    db_session.commit()
    with pytest.raises(SantaError) as exc:
        guest(db_session, event)
    assert exc.value.status_code == 409
    event.join_enabled = True
    event.status = "drawn"
    db_session.commit()
    with pytest.raises(SantaError) as exc:
        guest(db_session, event)
    assert exc.value.status_code == 409


def test_join_as_user(db_session, event):
    newcomer = create_user(db_session, "n@example.com", "newcomer")
    p = santa.join_as_user(db_session, event, newcomer)
    assert p.user_id == newcomer.id and p.source == "member"
    assert santa.join_as_user(db_session, event, newcomer).id == p.id
    assert santa.participant_for_user(db_session, event, newcomer).id == p.id


def test_token_lookup_and_rotation(db_session, event):
    p, token = guest(db_session, event)
    new = santa.regenerate_token(db_session, p)
    assert new != token
    with pytest.raises(SantaError) as exc:
        santa.participant_for_token(db_session, token)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Not found"
    assert santa.participant_for_token(db_session, new).id == p.id
    with pytest.raises(SantaError) as exc:
        santa.participant_for_token(db_session, "nonsense")
    assert exc.value.status_code == 404


def test_removed_participant_token_is_404(db_session, event):
    p, token = guest(db_session, event)
    p.status = "removed"
    db_session.commit()
    with pytest.raises(SantaError) as exc:
        santa.participant_for_token(db_session, token)
    assert exc.value.status_code == 404


def test_pin_leading_zeros_and_format(db_session, event):
    p, _ = guest(db_session, event)
    santa.set_pin(db_session, p, "0042")
    santa.verify_pin(db_session, p, "0042")
    for bad in ("42", "12345", "abcd", "00 42"):
        with pytest.raises(SantaError) as exc:
            santa.set_pin(db_session, p, bad)
        assert exc.value.status_code == 422
    with pytest.raises(SantaError) as exc:
        santa.verify_pin(db_session, p, "42")
    assert exc.value.status_code == 403
    with pytest.raises(SantaError) as exc:
        santa.verify_pin(db_session, p, None)
    assert exc.value.status_code == 403


def test_pin_hash_is_salted(db_session, event):
    a, _ = guest(db_session, event, "A One")
    b, _ = guest(db_session, event, "B Two")
    santa.set_pin(db_session, a, "0042")
    santa.set_pin(db_session, b, "0042")
    assert a.pin_hash != b.pin_hash
    assert "0042" not in a.pin_hash


def test_pin_lockout_after_five_failures(db_session, event):
    p, _ = guest(db_session, event)
    santa.set_pin(db_session, p, "0042")
    for _ in range(5):
        with pytest.raises(SantaError) as exc:
            santa.verify_pin(db_session, p, "9999")
        assert exc.value.status_code == 403
    with pytest.raises(SantaError) as exc:
        santa.verify_pin(db_session, p, "0042")
    assert exc.value.status_code == 429
    remaining = santa._aware(p.pin_locked_until) - datetime.now(timezone.utc)
    assert timedelta(minutes=14, seconds=50) < remaining <= timedelta(minutes=15)


def test_pin_lock_expires_and_failures_reset(db_session, event):
    p, _ = guest(db_session, event)
    santa.set_pin(db_session, p, "0042")
    for _ in range(5):
        with pytest.raises(SantaError):
            santa.verify_pin(db_session, p, "1111")
    p.pin_locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    santa.verify_pin(db_session, p, "0042")
    assert p.pin_failed == 0 and p.pin_locked_until is None
    db_session.expire_all()
    stored = db_session.get(SecretSantaParticipant, p.id)
    assert stored.pin_failed == 0 and stored.pin_locked_until is None


def test_successful_pin_resets_failures(db_session, event):
    p, _ = guest(db_session, event)
    santa.set_pin(db_session, p, "0042")
    for _ in range(4):
        with pytest.raises(SantaError):
            santa.verify_pin(db_session, p, "1111")
    santa.verify_pin(db_session, p, "0042")
    assert p.pin_failed == 0


def test_no_pin_set_passes(db_session, event):
    p, _ = guest(db_session, event)
    santa.verify_pin(db_session, p, None)
    santa.verify_pin(db_session, p, "1234")


def test_clear_pin_requires_correct_pin(db_session, event):
    p, _ = guest(db_session, event, pin="0042")
    with pytest.raises(SantaError):
        santa.clear_pin(db_session, p, "1111")
    assert p.pin_hash
    santa.clear_pin(db_session, p, "0042")
    assert p.pin_hash is None
    santa.verify_pin(db_session, p, None)


def test_reveal_before_draw_is_400(db_session, event):
    p, _ = guest(db_session, event)
    with pytest.raises(SantaError) as exc:
        santa.reveal(db_session, p, None)
    assert exc.value.status_code == 400
    assert p.revealed_at is None


def test_reveal_after_draw(db_session, event):
    giver, _ = guest(db_session, event, "Giver")
    receiver, _ = guest(db_session, event, "Receiver")
    receiver.about_likes = "chocolate"
    receiver.about_dislikes = "socks"
    receiver.about_notes = "size M"
    db_session.commit()
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    db_session.commit()
    assert giver.revealed_at is None
    out = santa.reveal(db_session, giver, None)["receiver"]
    assert out == {
        "id": receiver.id,
        "display_name": "Receiver",
        "likes": "chocolate",
        "dislikes": "socks",
        "notes": "size M",
        "wishlist_share_path": None,
        "wishlists": [],
    }
    assert giver.revealed_at is not None


def test_reveal_requires_pin_and_an_assignment(db_session, event):
    giver, _ = guest(db_session, event, "Giver", pin="0042")
    receiver, _ = guest(db_session, event, "Receiver")
    event.status = "drawn"
    db_session.commit()
    with pytest.raises(SantaError) as exc:
        santa.reveal(db_session, giver, "0042")
    assert exc.value.status_code == 404
    add_assignment(db_session, event, giver, receiver)
    with pytest.raises(SantaError) as exc:
        santa.reveal(db_session, giver, "1111")
    assert exc.value.status_code == 403
    assert giver.revealed_at is None
    assert santa.reveal(db_session, giver, "0042")["receiver"]["id"] == receiver.id


def test_reveal_creates_hidden_wishlist_share_once(db_session, event):
    owner = create_user(db_session, "w@example.com", "wisher")
    wishlist = create_wishlist(db_session, owner.id)
    giver, _ = guest(db_session, event, "Giver")
    receiver, _ = guest(db_session, event, "Receiver")
    santa.set_shared_wishlists(db_session, receiver, [wishlist.id])
    db_session.commit()
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    db_session.commit()
    first = santa.reveal(db_session, giver, None)["receiver"]["wishlist_share_path"]
    second = santa.reveal(db_session, giver, None)["receiver"]["wishlist_share_path"]
    assert first.startswith("/share/") and first == second
    shares = db_session.query(GuestWishlistShare).all()
    assert len(shares) == 1
    assert shares[0].secret_santa_participant_id == giver.id
    assert shares[0].wishlist_id == wishlist.id


def test_progress(db_session, event):
    a, token = guest(db_session, event, "A One")
    b, _ = guest(db_session, event, "B Two")
    b.status = "opted_out"
    santa.participant_for_token(db_session, token)
    a.revealed_at = a.last_seen_at
    db_session.commit()
    add_assignment(db_session, event, a, b)
    db_session.commit()
    assert santa.progress(event) == {
        "in_count": 3,
        "opted_out_count": 1,
        "opened_count": 1,
        "revealed_count": 1,
    }


def test_bad_pin_at_join_is_422(db_session, event):
    with pytest.raises(SantaError) as exc:
        guest(db_session, event, "Kevin", pin="12")
    assert exc.value.status_code == 422
    assert len(event.participants) == 2


def test_pin_failures_cannot_lose_updates(db_session, event):
    from tests.conftest import TestingSessionLocal

    p, _ = guest(db_session, event, pin="0042")
    other = TestingSessionLocal()
    try:
        stale = other.get(SecretSantaParticipant, p.id)
        assert stale.pin_failed == 0
        with pytest.raises(SantaError):
            santa.verify_pin(db_session, p, "1111")
        with pytest.raises(SantaError):
            santa.verify_pin(other, stale, "2222")
        other.expire_all()
        assert other.get(SecretSantaParticipant, p.id).pin_failed == 2
    finally:
        other.close()


@pytest.mark.parametrize("status", ["removed", "opted_out"])
def test_reveal_refused_for_inactive_giver(db_session, event, status):
    giver, _ = guest(db_session, event, "Giver")
    receiver, _ = guest(db_session, event, "Receiver")
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    giver.status = status
    db_session.commit()
    with pytest.raises(SantaError) as exc:
        santa.reveal(db_session, giver, None)
    assert exc.value.status_code == 403
    assert giver.revealed_at is None


def test_reveal_still_returns_receiver_who_opted_out(db_session, event):
    giver, _ = guest(db_session, event, "Giver")
    receiver, _ = guest(db_session, event, "Receiver")
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    receiver.status = "opted_out"
    db_session.commit()
    assert santa.reveal(db_session, giver, None)["receiver"]["id"] == receiver.id


def test_reveal_share_failure_leaves_no_revealed_at(db_session, event, monkeypatch):
    giver, _ = guest(db_session, event, "Giver")
    receiver, _ = guest(db_session, event, "Receiver")
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    db_session.commit()

    def boom(*a, **k):
        raise RuntimeError("share failed")

    monkeypatch.setattr(santa, "create_santa_wishlist_shares", boom)
    with pytest.raises(RuntimeError):
        santa.reveal(db_session, giver, None)
    db_session.rollback()
    db_session.expire_all()
    assert db_session.get(SecretSantaParticipant, giver.id).revealed_at is None


def _insert_rival(event_id, **kw):
    from tests.conftest import TestingSessionLocal

    other = TestingSessionLocal()
    try:
        other.add(SecretSantaParticipant(event_id=event_id, status="in", **kw))
        other.commit()
    finally:
        other.close()


def test_concurrent_same_name_join_is_409_not_500(db_session, event, monkeypatch):
    real = santa._active_count

    def racing(db, ev):
        _insert_rival(ev.id, display_name="Kevin", name_key="kevin", source="guest")
        return real(db, ev)

    monkeypatch.setattr(santa, "_active_count", racing)
    with pytest.raises(SantaError) as exc:
        guest(db_session, event, "Kevin")
    assert exc.value.status_code == 409
    assert "surname" in exc.value.detail


def test_concurrent_join_as_user_returns_single_row(db_session, event, monkeypatch):
    newcomer = create_user(db_session, "n@example.com", "newcomer")
    real = santa._active_count

    def racing(db, ev):
        _insert_rival(ev.id, display_name="newcomer", name_key="newcomer", source="member", user_id=newcomer.id)
        return real(db, ev)

    monkeypatch.setattr(santa, "_active_count", racing)
    p = santa.join_as_user(db_session, event, newcomer)
    assert p.user_id == newcomer.id
    rows = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=newcomer.id).all()
    assert len(rows) == 1


def test_one_participant_row_per_user_per_event(db_session, event):
    from sqlalchemy.exc import IntegrityError

    existing = db_session.query(SecretSantaParticipant).filter(SecretSantaParticipant.user_id.isnot(None)).first()
    db_session.add(
        SecretSantaParticipant(
            event_id=event.id, user_id=existing.user_id, display_name="Dup", name_key="dup", source="member"
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_seed_survives_name_race(db_session, event, monkeypatch):
    late = create_user(db_session, "late@example.com", "latecomer")
    from app.models.group import GroupMember

    db_session.add(GroupMember(group_id=event.group_id, user_id=late.id))
    db_session.commit()
    real = santa._unique_member_name
    fired = []

    def racing(taken, user):
        if not fired:
            fired.append(1)
            _insert_rival(event.id, display_name="latecomer", name_key="latecomer", source="guest")
        return real(taken, user)

    monkeypatch.setattr(santa, "_unique_member_name", racing)
    santa.seed_participants(db_session, event)
    mine = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=late.id).one()
    assert mine.name_key != "latecomer"


def test_clashing_long_member_names_stay_within_column(db_session):
    from app.models.user import User

    a = create_user(db_session, "a@example.com", "a1")
    b = create_user(db_session, "b@example.com", "b1")
    c = create_user(db_session, "c@example.com", "c1")
    for u in (a, b, c):
        u.full_name = "z" * 100
    db_session.commit()
    event = make_event(db_session, make_group(db_session, a, [b, c]), a)
    names = [p.display_name for p in event.participants]
    keys = [p.name_key for p in event.participants]
    assert len(names) == 3 and len(set(keys)) == 3
    assert all(len(n) <= 100 for n in names) and all(len(k) <= 100 for k in keys)
