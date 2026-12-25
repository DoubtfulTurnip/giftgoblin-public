import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.api import santa_public
from app.api.secret_santa import opt_back_in, opt_out
from app.models.group import SecretSantaParticipant
from app.models.wishlist import GuestWishlistShare
from app.services import santa, santa_mail
from tests.conftest import TestingSessionLocal, auth_headers, create_user, create_wishlist
from tests.santa_helpers import add_assignment, make_event, make_group


@pytest.fixture(autouse=True)
def stub_mail(monkeypatch):
    sent = []
    monkeypatch.setattr("app.core.mailer.send_email", lambda to, s, t, h=None: sent.append(to) or True)
    monkeypatch.setattr(santa_mail, "_dispatch", lambda fn, *a: fn(*a))
    monkeypatch.setattr(santa_mail, "email_enabled", lambda: True)
    return sent


def setup_event(db, **kw):
    owner = create_user(db, "owner@example.com", "owner")
    group = make_group(db, owner)
    return owner, group, make_event(db, group, owner, **kw)


def join(client, event, name="Zed", **extra):
    return client.post(f"/api/santa/join/{event.join_token}", json={"display_name": name, **extra})


def force_status(event_id, status):
    other = TestingSessionLocal()
    try:
        other.execute(text("UPDATE secret_santa_events SET status = :s WHERE id = :i"), {"s": status, "i": event_id})
        other.commit()
    finally:
        other.close()


# A1: email-link rate limit and email validation
def test_email_link_rate_limited_per_token(client, db_session, stub_mail):
    owner, group, event = setup_event(db_session)
    t1 = join(client, event, "One", email="one@example.com").json()["token"]
    t2 = join(client, event, "Two", email="two@example.com").json()["token"]
    stub_mail.clear()
    for _ in range(3):
        assert client.post(f"/api/santa/me/{t1}/email-link").status_code == 200
    assert client.post(f"/api/santa/me/{t1}/email-link").status_code == 429
    assert client.post(f"/api/santa/me/{t2}/email-link").status_code == 200
    assert len(stub_mail) == 4


@pytest.mark.parametrize("bad", ["nope", "a@b", "a b@c.com", "@x.com", "x" * 250 + "@a.com"])
def test_invalid_email_rejected_everywhere(client, db_session, bad):
    owner, group, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    assert join(client, event, "Bad", email=bad).status_code == 422
    assert client.patch(f"/api/santa/me/{token}", json={"email": bad}).status_code == 422
    base = f"/api/groups/{group.id}/secret-santa/{event.id}/participants"
    h = auth_headers(owner)
    assert client.post(base, json={"display_name": "Gran", "email": bad}, headers=h).status_code == 422
    pid = db_session.query(SecretSantaParticipant).filter_by(display_name="Zed").one().id
    assert client.patch(f"{base}/{pid}", json={"email": bad}, headers=h).status_code == 422


def test_empty_or_null_email_clears(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event, "Zed", email="z@example.com").json()["token"]
    assert client.patch(f"/api/santa/me/{token}", json={"email": ""}).status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["email"] is None
    client.patch(f"/api/santa/me/{token}", json={"email": "z@example.com"})
    assert client.patch(f"/api/santa/me/{token}", json={"email": None}).status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["email"] is None


# A3: email disabled
def test_email_link_503_when_email_off(client, db_session, monkeypatch, stub_mail):
    owner, group, event = setup_event(db_session)
    token = join(client, event, "Zed", email="z@example.com").json()["token"]
    stub_mail.clear()
    monkeypatch.setattr(santa_mail, "email_enabled", lambda: False)
    r = client.post(f"/api/santa/me/{token}/email-link")
    assert r.status_code == 503
    assert r.json() == {"detail": "Email is not set up on this site."}
    assert stub_mail == []


def test_email_enabled_false_on_config_error(monkeypatch):
    monkeypatch.undo()

    def boom():
        raise RuntimeError("db gone")

    monkeypatch.setattr("app.core.mailer._load_config", boom)
    assert santa_mail.email_enabled() is False
    monkeypatch.setattr("app.core.mailer._load_config", lambda: type("C", (), {"enabled": True})())
    assert santa_mail.email_enabled() is True


# B1: PIN replacement needs the current PIN
def pin_url(token):
    return f"/api/santa/me/{token}/pin"


def test_first_pin_needs_no_current(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event).json()["token"]
    assert client.put(pin_url(token), json={"pin": "1234"}).status_code == 200


def test_replace_pin_without_current_is_403_and_old_pin_works(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event, pin="1234").json()["token"]
    r = client.put(pin_url(token), json={"pin": "5678"})
    assert r.status_code == 403 and r.json()["detail"] == "Enter your current PIN to change it."
    p = db_session.query(SecretSantaParticipant).filter_by(display_name="Zed").one()
    db_session.refresh(p)
    assert p.pin_failed == 0
    santa.verify_pin(db_session, p, "1234")


def test_wrong_current_pin_counts_and_locks(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event, pin="1234").json()["token"]
    for _ in range(4):
        r = client.put(pin_url(token), json={"pin": "5678", "current_pin": "0000"})
        assert r.status_code == 403
    r = client.put(pin_url(token), json={"pin": "5678", "current_pin": "0000"})
    assert r.status_code == 403
    r = client.put(pin_url(token), json={"pin": "5678", "current_pin": "1234"})
    assert r.status_code == 429


def test_correct_current_pin_replaces(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event, pin="1234").json()["token"]
    assert client.put(pin_url(token), json={"pin": "5678", "current_pin": "1234"}).status_code == 200
    p = db_session.query(SecretSantaParticipant).filter_by(display_name="Zed").one()
    db_session.refresh(p)
    santa.verify_pin(db_session, p, "5678")
    with pytest.raises(santa.SantaError):
        santa.verify_pin(db_session, p, "1234")


# B2 and B3: wishlist shares
def drawn_with_wishlist(client, db):
    owner, group, event = setup_event(db)
    acc = create_user(db, "acc@example.com", "acc")
    acc_token = client.post(
        f"/api/santa/join/{event.join_token}", json={"display_name": "x", "as_account": True}, headers=auth_headers(acc)
    ).json()["token"]
    giver_token = join(client, event, "Giver").json()["token"]
    wl = create_wishlist(db, acc.id, "Mine")
    client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": wl.id}, headers=auth_headers(acc))
    giver = db.query(SecretSantaParticipant).filter_by(display_name="Giver").one()
    receiver = db.query(SecretSantaParticipant).filter_by(user_id=acc.id).one()
    add_assignment(db, event, giver, receiver)
    event.status = "drawn"
    db.commit()
    return acc, acc_token, giver_token, wl, event


def share_token(client, giver_token):
    path = client.post(f"/api/santa/me/{giver_token}/reveal", json={}).json()["receiver"]["wishlist_share_path"]
    return path.split("/")[-1]


def test_clearing_wishlist_revokes_shares(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    tok = share_token(client, giver_token)
    assert client.get(f"/api/guest/{tok}").status_code == 200
    assert client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": None}).status_code == 200
    r = client.get(f"/api/guest/{tok}")
    assert r.status_code == 404 and "no longer active" in r.json()["detail"]


def test_replacing_wishlist_revokes_old_share(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    tok = share_token(client, giver_token)
    other = create_wishlist(db_session, acc.id, "Other")
    assert client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": other.id}, headers=auth_headers(acc)).status_code == 200
    assert client.get(f"/api/guest/{tok}").status_code == 404
    tok2 = share_token(client, giver_token)
    assert tok2 != tok and client.get(f"/api/guest/{tok2}").status_code == 200


def test_unchanged_wishlist_keeps_share(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    tok = share_token(client, giver_token)
    client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": wl.id}, headers=auth_headers(acc))
    assert client.get(f"/api/guest/{tok}").status_code == 200


def test_reveal_after_complete_makes_no_share(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    event.status = "complete"
    db_session.commit()
    r = client.post(f"/api/santa/me/{giver_token}/reveal", json={})
    assert r.status_code == 200 and r.json()["receiver"]["wishlist_share_path"] is None
    assert db_session.query(GuestWishlistShare).filter_by(is_active=True).count() == 0


# B4: opt-out and opt-in lock the event before checking pending
def two_members(db):
    owner = create_user(db, "owner@example.com", "owner")
    member = create_user(db, "m0@example.com", "member0")
    group = make_group(db, owner, [member])
    return owner, member, group, make_event(db, group, owner)


@pytest.mark.parametrize("fn,start", [(opt_out, "in"), (opt_back_in, "opted_out")])
def test_legacy_opt_routes_lock_before_pending_check(db_session, fn, start):
    owner, member, group, event = two_members(db_session)
    part = db_session.query(SecretSantaParticipant).filter_by(user_id=member.id).one()
    part.status = start
    db_session.commit()
    db_session.refresh(member)
    db_session.refresh(group)
    assert event.status == "pending"
    force_status(event.id, "drawn")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(fn(group.id, event.id, current_user=member, db=db_session))
    assert exc.value.status_code == 400
    db_session.expire_all()
    assert db_session.get(SecretSantaParticipant, part.id).status == start


@pytest.mark.parametrize("fn,start", [(santa_public.opt_out, "in"), (santa_public.opt_in, "opted_out")])
def test_public_opt_routes_lock_before_pending_check(db_session, fn, start):
    owner, group, event = setup_event(db_session)
    p, _ = santa.join_as_guest(db_session, event, "Zed", None, None, None)
    p.status = start
    db_session.commit()
    assert p.event.status == "pending"
    force_status(event.id, "drawn")
    with pytest.raises(HTTPException) as exc:
        fn(db=db_session, p=p)
    assert exc.value.status_code == 400
    db_session.expire_all()
    assert db_session.get(SecretSantaParticipant, p.id).status == start


# C: nudge rate limit
def test_nudge_rate_limited(client, db_session):
    owner, group, event = setup_event(db_session)
    url = f"/api/groups/{group.id}/secret-santa/{event.id}/nudge"
    h = auth_headers(owner)
    for _ in range(5):
        assert client.post(url, json={"kind": "not_opened"}, headers=h).status_code == 200
    assert client.post(url, json={"kind": "not_opened"}, headers=h).status_code == 429


def reveal_wishlists(client, giver_token):
    return client.post(f"/api/santa/me/{giver_token}/reveal", json={}).json()["receiver"]["wishlists"]


def test_share_several_wishlists_with_santa(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    second = create_wishlist(db_session, acc.id, "Second")
    r = client.patch(
        f"/api/santa/me/{acc_token}", json={"wishlist_ids": [wl.id, second.id]}, headers=auth_headers(acc)
    )
    assert r.status_code == 200
    me = client.get(f"/api/santa/me/{acc_token}", headers=auth_headers(acc)).json()["me"]
    assert sorted(me["wishlist_ids"]) == sorted([wl.id, second.id])
    shares = reveal_wishlists(client, giver_token)
    assert sorted(s["name"] for s in shares) == ["Mine", "Second"]
    for s in shares:
        assert client.get(f"/api/guest/{s['path'].split('/')[-1]}").status_code == 200
    again = reveal_wishlists(client, giver_token)
    assert [s["path"] for s in again] == [s["path"] for s in shares]


def test_unsharing_one_wishlist_keeps_the_other(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    second = create_wishlist(db_session, acc.id, "Second")
    client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_ids": [wl.id, second.id]}, headers=auth_headers(acc))
    shares = {s["name"]: s["path"].split("/")[-1] for s in reveal_wishlists(client, giver_token)}
    assert client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_ids": [second.id]}, headers=auth_headers(acc)).status_code == 200
    assert client.get(f"/api/guest/{shares['Mine']}").status_code == 404
    assert client.get(f"/api/guest/{shares['Second']}").status_code == 200
    assert [s["name"] for s in reveal_wishlists(client, giver_token)] == ["Second"]


def test_wishlist_ids_must_all_be_owned(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    other = create_user(db_session, "other@example.com", "other")
    theirs = create_wishlist(db_session, other.id, "Theirs")
    r = client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_ids": [wl.id, theirs.id]}, headers=auth_headers(acc))
    assert r.status_code == 404 and "Theirs" not in r.text
    me = client.get(f"/api/santa/me/{acc_token}", headers=auth_headers(acc)).json()["me"]
    assert me["wishlist_ids"] == [wl.id]


def test_guest_cannot_share_wishlists_but_can_clear(client, db_session):
    owner, group, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    wl = create_wishlist(db_session, owner.id, "Mine")
    assert client.patch(f"/api/santa/me/{token}", json={"wishlist_ids": [wl.id]}).status_code == 403
    assert client.patch(f"/api/santa/me/{token}", json={"wishlist_ids": []}).status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["wishlist_ids"] == []


def test_deleting_a_shared_wishlist_drops_it_from_the_reveal(client, db_session):
    acc, acc_token, giver_token, wl, event = drawn_with_wishlist(client, db_session)
    second = create_wishlist(db_session, acc.id, "Second")
    client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_ids": [wl.id, second.id]}, headers=auth_headers(acc))
    db_session.delete(second)
    db_session.commit()
    assert [s["name"] for s in reveal_wishlists(client, giver_token)] == ["Mine"]
