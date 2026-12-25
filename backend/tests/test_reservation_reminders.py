from datetime import datetime, timedelta, timezone

import pytest

from app.models.notification import Notification
from app.models.wishlist import Item, ItemReservation
from app.services.reservation_reminders import build_push, send_expiry_warnings
from app.services.reservation_emails import ExpiringReservation

from .conftest import auth_headers, create_user, create_wishlist


@pytest.fixture(autouse=True)
def capture_push(monkeypatch):
    sent = []
    monkeypatch.setattr("app.core.push.deliver_async", lambda items: sent.extend(items))
    return sent


def _reserve(db, buyer, owner, wl, title, hours_left):
    item = Item(title=title, wishlist_id=wl.id, owner_id=owner.id, quantity=1)
    db.add(item)
    db.commit()
    now = datetime.now(timezone.utc)
    reservation = ItemReservation(
        item_id=item.id, user_id=buyer.id, quantity=1, expires_at=now + timedelta(hours=hours_left)
    )
    db.add(reservation)
    db.commit()
    return reservation


def _run(db, mails):
    return send_expiry_warnings(
        db,
        send_email=lambda *args: mails.append(args),
        wrap_html=lambda content: f"<wrapped>{content}</wrapped>",
        frontend_url="https://gifts.example.com",
    )


def test_email_and_push_go_out_by_default(db_session, capture_push):
    owner = create_user(db_session, "o@example.com", "owner")
    buyer = create_user(db_session, "b@example.com", "buyer")
    wl = create_wishlist(db_session, owner.id)
    _reserve(db_session, buyer, owner, wl, "Lego", 20)

    mails = []
    assert _run(db_session, mails) == {"emails": 1, "pushes": 1}
    assert mails[0][0] == "b@example.com"
    assert mails[0][3].startswith("<wrapped>")
    note = db_session.query(Notification).one()
    assert note.user_id == buyer.id and "tomorrow" in note.title
    assert [(uid, title) for uid, title, *_ in capture_push] == [(buyer.id, note.title)]


def test_each_channel_follows_the_users_setting(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    email_only = create_user(db_session, "e@example.com", "emailonly")
    push_only = create_user(db_session, "p@example.com", "pushonly")
    neither = create_user(db_session, "n@example.com", "neither")
    email_only.notify_reservation_push = False
    push_only.notify_reservation_reminders = False
    neither.notify_reservation_push = False
    neither.notify_reservation_reminders = False
    db_session.commit()
    wl = create_wishlist(db_session, owner.id)
    rows = [_reserve(db_session, u, owner, wl, f"Gift {u.username}", 10) for u in (email_only, push_only, neither)]

    mails = []
    assert _run(db_session, mails) == {"emails": 1, "pushes": 1}
    assert [m[0] for m in mails] == ["e@example.com"]
    assert [n.user_id for n in db_session.query(Notification).all()] == [push_only.id]
    db_session.expire_all()
    assert all(r.expiry_warning_sent_at is not None for r in rows)


def test_nobody_is_warned_twice(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    buyer = create_user(db_session, "b@example.com", "buyer")
    wl = create_wishlist(db_session, owner.id)
    _reserve(db_session, buyer, owner, wl, "Lego", 12)

    mails = []
    _run(db_session, mails)
    assert _run(db_session, mails) == {"emails": 0, "pushes": 0}
    assert len(mails) == 1 and db_session.query(Notification).count() == 1


def test_reservations_far_from_ending_are_left_alone(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    buyer = create_user(db_session, "b@example.com", "buyer")
    wl = create_wishlist(db_session, owner.id)
    _reserve(db_session, buyer, owner, wl, "Lego", 24 * 4)

    mails = []
    assert _run(db_session, mails) == {"emails": 0, "pushes": 0}
    assert mails == [] and db_session.query(Notification).count() == 0


def test_several_reservations_become_one_email_and_one_push(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    buyer = create_user(db_session, "b@example.com", "buyer")
    wl = create_wishlist(db_session, owner.id)
    for title in ("Lego", "Book", "Game"):
        _reserve(db_session, buyer, owner, wl, title, 8)

    mails = []
    assert _run(db_session, mails) == {"emails": 1, "pushes": 1}
    assert "3 of your reserved gifts" in mails[0][1]
    assert db_session.query(Notification).one().title == "3 reservations end tomorrow"


def test_push_wording():
    when = datetime.now(timezone.utc)
    one = [ExpiringReservation("Lego", "List", "Matt", 1, when)]
    many = [ExpiringReservation(t, "List", "Matt", 1, when) for t in ("A", "B", "C", "D")]
    assert build_push(one) == ("Your reservation ends tomorrow", "Lego goes back to being available to others tomorrow unless you buy it.")
    title, body = build_push(many)
    assert title == "4 reservations end tomorrow" and body.startswith("A, B and 2 more go back")


def test_profile_settings_can_turn_each_channel_on_and_off(client, db_session):
    user = create_user(db_session, "u@example.com", "user")
    me = client.get("/api/users/me", headers=auth_headers(user)).json()
    assert me["notify_reservation_reminders"] is True and me["notify_reservation_push"] is True

    res = client.put(
        "/api/users/me",
        headers=auth_headers(user),
        data={"notify_reservation_push": "false"},
    )
    assert res.status_code == 200
    assert res.json()["user"]["notify_reservation_push"] is False
    assert res.json()["user"]["notify_reservation_reminders"] is True

    res = client.put("/api/users/me", headers=auth_headers(user), data={"notify_reservation_reminders": "false"})
    assert res.json()["user"]["notify_reservation_reminders"] is False
    assert res.json()["user"]["notify_reservation_push"] is False
