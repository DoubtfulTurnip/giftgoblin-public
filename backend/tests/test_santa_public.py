import json

import pytest

from app.models.group import SecretSantaAssignment, SecretSantaParticipant
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import add_assignment, make_event, make_group


@pytest.fixture(autouse=True)
def no_real_mail(monkeypatch):
    monkeypatch.setattr("app.core.mailer.send_email", lambda *a, **k: True)
    monkeypatch.setattr("app.services.santa_mail._dispatch", lambda fn, *args: fn(*args))
    monkeypatch.setattr("app.services.santa_mail.email_enabled", lambda: True)


def setup_event(db, **kw):
    owner = create_user(db, "owner@example.com", "owner")
    group = make_group(db, owner)
    event = make_event(db, group, owner, **kw)
    return owner, event


def join(client, event, name="Zed", **extra):
    return client.post(f"/api/santa/join/{event.join_token}", json={"display_name": name, **extra})


def count(db, event):
    db.expire_all()
    return db.query(SecretSantaParticipant).filter(SecretSantaParticipant.event_id == event.id).count()


def drawn_pair(db, client, pin=None):
    owner, event = setup_event(db, budget=20, currency="GBP")
    a = join(client, event, "Alice", **({"pin": pin} if pin else {})).json()
    b = join(client, event, "Bobby").json()
    parts = {p.display_name: p for p in db.query(SecretSantaParticipant).filter_by(event_id=event.id)}
    add_assignment(db, event, parts["Alice"], parts["Bobby"])
    add_assignment(db, event, parts["Bobby"], parts["Alice"])
    event.status = "drawn"
    db.commit()
    return owner, event, a["token"], b["token"], parts


def test_join_info_has_no_names(client, db_session):
    owner, event = setup_event(db_session, budget=15, currency="EUR", description="Fun")
    join(client, event, "Secretname")
    r = client.get(f"/api/santa/join/{event.join_token}")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Secret Santa"
    assert body["budget"] == 15
    assert body["currency"] == "EUR"
    assert body["description"] == "Fun"
    assert body["joined_count"] == 2
    assert body["join_open"] is True
    assert body["organiser_name"]
    assert "Secretname" not in r.text
    assert r.headers["cache-control"] == "no-store"


def test_join_info_has_id_and_status(client, db_session):
    owner, event = setup_event(db_session)
    body = client.get(f"/api/santa/join/{event.join_token}").json()
    assert body["id"] == event.id
    assert body["status"] == "pending"
    event.status = "drawn"
    db_session.commit()
    body = client.get(f"/api/santa/join/{event.join_token}").json()
    assert body["id"] == event.id
    assert body["status"] == "drawn"
    assert body["join_open"] is False


def test_join_info_unknown_token(client):
    r = client.get("/api/santa/join/nope")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not found"}


def test_join_happy_path_token_works(client, db_session):
    _, event = setup_event(db_session)
    r = join(client, event, "Zed", email="z@example.com", about={"likes": "tea"}, pin="0042")
    assert r.status_code == 200
    body = r.json()
    assert body["display_name"] == "Zed"
    assert body["personal_path"] == f"/santa/me/{body['token']}"
    me = client.get(f"/api/santa/me/{body['token']}")
    assert me.status_code == 200
    assert me.json()["me"]["display_name"] == "Zed"
    assert me.json()["me"]["has_pin"] is True
    assert me.json()["me"]["about"]["likes"] == "tea"
    assert me.json()["assignment"] == {"state": "none"}


def test_join_duplicate_name_case_and_spacing(client, db_session):
    _, event = setup_event(db_session)
    assert join(client, event, "Sam Smith").status_code == 200
    r = join(client, event, "  sam   SMITH ")
    assert r.status_code == 409
    assert "surname" in r.json()["detail"]


def test_join_shared_email_ok(client, db_session):
    _, event = setup_event(db_session)
    assert join(client, event, "One", email="same@example.com").status_code == 200
    assert join(client, event, "Two", email="same@example.com").status_code == 200


def test_join_blocked_cases(client, db_session):
    _, event = setup_event(db_session)
    before = count(db_session, event)
    event.join_enabled = False
    db_session.commit()
    assert join(client, event, "Late").status_code == 409
    event.join_enabled = True
    event.status = "drawn"
    db_session.commit()
    assert join(client, event, "Late").status_code == 409
    r = client.post("/api/santa/join/missing", json={"display_name": "X"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Not found"}
    assert count(db_session, event) == before


def test_join_invalid_pin(client, db_session):
    _, event = setup_event(db_session)
    assert join(client, event, "Pinny", pin="12").status_code == 422


def test_join_as_account(client, db_session):
    _, event = setup_event(db_session)
    user = create_user(db_session, "acc@example.com", "acc")
    r = client.post(
        f"/api/santa/join/{event.join_token}",
        json={"display_name": "ignored", "as_account": True},
        headers=auth_headers(user),
    )
    assert r.status_code == 200
    assert r.json()["token"]


def _account_join(client, event, user):
    return client.post(
        f"/api/santa/join/{event.join_token}",
        json={"display_name": "ignored", "as_account": True},
        headers=auth_headers(user),
    )


def test_join_as_account_twice_keeps_first_token(client, db_session):
    _, event = setup_event(db_session)
    user = create_user(db_session, "acc@example.com", "acc")
    first = _account_join(client, event, user)
    assert first.status_code == 200
    second = _account_join(client, event, user)
    assert second.status_code == 409
    assert second.json() == {
        "detail": "You have already joined. Open your personal link, or ask the organiser for a new one."
    }
    assert client.get(f"/api/santa/me/{first.json()['token']}").status_code == 200


def test_join_as_account_closed_cases(client, db_session):
    _, event = setup_event(db_session)
    user = create_user(db_session, "acc@example.com", "acc")
    token = _account_join(client, event, user).json()["token"]
    event.join_enabled = False
    db_session.commit()
    r = _account_join(client, event, user)
    assert r.status_code == 409
    assert r.json()["detail"] == "This Secret Santa is not accepting new people."
    event.join_enabled = True
    event.status = "drawn"
    db_session.commit()
    r = _account_join(client, event, user)
    assert r.status_code == 409
    assert r.json()["detail"] == "This Secret Santa is not accepting new people."
    assert client.get(f"/api/santa/me/{token}").status_code == 200


def test_join_as_account_seeded_member_gets_token(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    group = make_group(db_session, owner)
    event = make_event(db_session, group, owner)
    r = _account_join(client, event, owner)
    assert r.status_code == 200
    assert client.get(f"/api/santa/me/{r.json()['token']}").status_code == 200
    assert _account_join(client, event, owner).status_code == 409


def test_join_as_account_requires_login(client, db_session):
    _, event = setup_event(db_session)
    r = client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "x", "as_account": True})
    assert r.status_code == 401


def test_join_rate_limited(client, db_session):
    _, event = setup_event(db_session)
    codes = [join(client, event, f"P{i}").status_code for i in range(11)]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


def test_me_shape_and_no_store(client, db_session):
    _, event = setup_event(db_session, budget=20, currency="GBP")
    token = join(client, event, "Zed").json()["token"]
    r = client.get(f"/api/santa/me/{token}")
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert set(body) == {"event", "me", "roster", "progress", "assignment"}
    assert body["event"]["id"] == event.id
    assert body["event"]["currency"] == "GBP"
    assert set(body["me"]) >= {
        "display_name", "email", "email_nudges", "has_pin", "about", "link_saved", "can_share_wishlist",
    }
    assert body["me"]["can_share_wishlist"] is False
    assert {"display_name": "Zed", "status": "in"} in body["roster"]
    assert body["progress"]["in_count"] == 2
    db_session.expire_all()
    p = db_session.query(SecretSantaParticipant).filter_by(display_name="Zed").one()
    assert p.last_seen_at is not None


def test_me_never_leaks_receiver(client, db_session):
    _, event, a_token, b_token, parts = drawn_pair(db_session, client)
    r = client.get(f"/api/santa/me/{a_token}")
    assert r.status_code == 200
    assert r.json()["assignment"] == {"state": "hidden"}
    assert "receiver" not in r.text
    assert "receiver_participant" not in r.text
    assert "giver" not in r.text
    assert "wishlist_share_path" not in r.text
    assert "/share/" not in r.text
    for key in ("likes", "dislikes"):
        assert key not in json.dumps({k: v for k, v in r.json().items() if k != "me"})


def test_me_locked_state_with_pin(client, db_session):
    _, event, a_token, b_token, parts = drawn_pair(db_session, client, pin="0042")
    assert client.get(f"/api/santa/me/{a_token}").json()["assignment"]["state"] == "locked"
    assert client.get(f"/api/santa/me/{b_token}").json()["assignment"]["state"] == "hidden"


def test_me_state_none_without_assignment(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    event.status = "drawn"
    db_session.commit()
    assert client.get(f"/api/santa/me/{token}").json()["assignment"]["state"] == "none"


def test_bad_token_404(client):
    for method, path in [
        ("get", "/me/bad"), ("patch", "/me/bad"), ("put", "/me/bad/pin"), ("delete", "/me/bad/pin"),
        ("post", "/me/bad/reveal"), ("post", "/me/bad/opt-out"), ("post", "/me/bad/opt-in"),
        ("post", "/me/bad/link-saved"), ("post", "/me/bad/email-link"),
    ]:
        kwargs = {"json": {}} if method in ("patch", "put") or path.endswith("reveal") else {}
        r = getattr(client, method)(f"/api/santa{path}", **kwargs)
        assert r.status_code == 404, path
        assert r.json() == {"detail": "Not found"}, path
        assert r.headers["cache-control"] == "no-store", path


def test_reveal_correct_and_wrong_pin(client, db_session):
    _, event, a_token, b_token, parts = drawn_pair(db_session, client, pin="0042")
    wrong = client.post(f"/api/santa/me/{a_token}/reveal", json={"pin": "1111"})
    assert wrong.status_code == 403
    assert "Bobby" not in wrong.text
    ok = client.post(f"/api/santa/me/{a_token}/reveal", json={"pin": "0042"})
    assert ok.status_code == 200
    assert ok.json()["receiver"]["display_name"] == "Bobby"
    assert ok.headers["cache-control"] == "no-store"


def test_reveal_before_draw_400(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    assert client.post(f"/api/santa/me/{token}/reveal", json={}).status_code == 400


def test_reveal_rate_limited(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    responses = [client.post(f"/api/santa/me/{token}/reveal", json={}) for _ in range(11)]
    assert responses[10].status_code == 429
    assert responses[10].headers["cache-control"] == "no-store"


def test_rotated_token_returns_404(client, db_session):
    from app.services import santa

    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    p = db_session.query(SecretSantaParticipant).filter_by(display_name="Zed").one()
    new = santa.regenerate_token(db_session, p)
    assert client.get(f"/api/santa/me/{token}").status_code == 404
    assert client.get(f"/api/santa/me/{new}").status_code == 200


def test_pin_set_and_clear(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    assert client.put(f"/api/santa/me/{token}/pin", json={"pin": "abc"}).status_code == 422
    assert client.put(f"/api/santa/me/{token}/pin", json={"pin": "0042"}).status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["has_pin"] is True
    assert client.put(f"/api/santa/me/{token}/pin", json={"pin": "abc", "current_pin": "0042"}).status_code == 422
    r = client.request("DELETE", f"/api/santa/me/{token}/pin", json={"pin": "9999"})
    assert r.status_code == 403
    r = client.request("DELETE", f"/api/santa/me/{token}/pin", json={"pin": "0042"})
    assert r.status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["has_pin"] is False


def test_opt_out_in_before_draw_and_blocked_after(client, db_session):
    _, event, a_token, b_token, parts = drawn_pair(db_session, client)
    assert client.post(f"/api/santa/me/{a_token}/opt-out").status_code == 400
    assert client.post(f"/api/santa/me/{a_token}/opt-in").status_code == 400
    event.status = "pending"
    db_session.commit()
    assert client.post(f"/api/santa/me/{a_token}/opt-out").status_code == 200
    roster = client.get(f"/api/santa/me/{a_token}").json()["roster"]
    assert {"display_name": "Alice", "status": "opted_out"} in roster
    assert client.post(f"/api/santa/me/{a_token}/opt-in").status_code == 200
    roster = client.get(f"/api/santa/me/{a_token}").json()["roster"]
    assert {"display_name": "Alice", "status": "in"} in roster






def test_link_saved(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    assert client.get(f"/api/santa/me/{token}").json()["me"]["link_saved"] is False
    assert client.post(f"/api/santa/me/{token}/link-saved").status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["link_saved"] is True


def test_email_link_sends(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    assert client.post(f"/api/santa/me/{token}/email-link").status_code == 400
    client.patch(f"/api/santa/me/{token}", json={"email": "z@example.com"})
    r = client.post(f"/api/santa/me/{token}/email-link")
    assert r.status_code == 200
    assert r.json() == {"sent": True}


def test_patch_fields(client, db_session):
    _, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    r = client.patch(
        f"/api/santa/me/{token}",
        json={"email": "n@example.com", "email_nudges": False, "about": {"likes": "x", "dislikes": "y", "notes": "z"}},
    )
    assert r.status_code == 200
    me = client.get(f"/api/santa/me/{token}").json()["me"]
    assert me["email"] == "n@example.com"
    assert me["email_nudges"] is False
    assert me["about"] == {"likes": "x", "dislikes": "y", "notes": "z"}


def test_patch_rename_clash_and_ok(client, db_session):
    _, event = setup_event(db_session)
    join(client, event, "Sam Smith")
    token = join(client, event, "Zed").json()["token"]
    r = client.patch(f"/api/santa/me/{token}", json={"display_name": " sam  smith"})
    assert r.status_code == 409
    assert "surname" in r.json()["detail"]
    assert client.patch(f"/api/santa/me/{token}", json={"display_name": "ZED"}).status_code == 200
    assert client.patch(f"/api/santa/me/{token}", json={"display_name": "Zedd"}).status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["display_name"] == "Zedd"


def test_patch_wishlist_rejected_for_guest(client, db_session):
    owner, event = setup_event(db_session)
    token = join(client, event, "Zed").json()["token"]
    wl = create_wishlist(db_session, owner.id)
    r = client.patch(f"/api/santa/me/{token}", json={"wishlist_id": wl.id})
    assert r.status_code == 403


def test_patch_wishlist_ownership_and_share_flow(client, db_session):
    owner, event = setup_event(db_session)
    acc = create_user(db_session, "acc@example.com", "acc")
    other = create_user(db_session, "other@example.com", "other")
    r = client.post(
        f"/api/santa/join/{event.join_token}", json={"display_name": "x", "as_account": True}, headers=auth_headers(acc)
    )
    acc_token = r.json()["token"]
    giver_token = join(client, event, "Giver").json()["token"]
    mine = create_wishlist(db_session, acc.id, "Mine")
    theirs = create_wishlist(db_session, other.id, "Theirs")
    assert client.get(f"/api/santa/me/{acc_token}", headers=auth_headers(acc)).json()["me"]["can_share_wishlist"] is True
    denied = client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": theirs.id}, headers=auth_headers(acc))
    assert denied.status_code == 404
    assert denied.json() == {"detail": "Not found"}
    assert "Theirs" not in denied.text
    assert client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": mine.id}, headers=auth_headers(acc)).status_code == 200

    giver = db_session.query(SecretSantaParticipant).filter_by(display_name="Giver").one()
    receiver = db_session.query(SecretSantaParticipant).filter_by(user_id=acc.id).one()
    add_assignment(db_session, event, giver, receiver)
    event.status = "drawn"
    db_session.commit()
    rev = client.post(f"/api/santa/me/{giver_token}/reveal", json={})
    assert rev.status_code == 200
    path = rev.json()["receiver"]["wishlist_share_path"]
    assert path.startswith("/share/")
    assert client.get(f"/api/guest/{path.split('/')[-1]}").status_code == 200

    assert client.patch(f"/api/santa/me/{acc_token}", json={"wishlist_id": None}).status_code == 200
    db_session.expire_all()
    assert receiver.wishlist_id is None


def test_me_has_wishlist_id_and_status(client, db_session):
    owner, event = setup_event(db_session)
    acc = create_user(db_session, "acc2@example.com", "acc2")
    r = client.post(
        f"/api/santa/join/{event.join_token}", json={"display_name": "x", "as_account": True}, headers=auth_headers(acc)
    )
    token = r.json()["token"]
    me = client.get(f"/api/santa/me/{token}", headers=auth_headers(acc)).json()["me"]
    assert me["wishlist_id"] is None
    assert me["status"] == "in"
    mine = create_wishlist(db_session, acc.id, "Mine")
    assert client.patch(f"/api/santa/me/{token}", json={"wishlist_id": mine.id}, headers=auth_headers(acc)).status_code == 200
    assert client.get(f"/api/santa/me/{token}", headers=auth_headers(acc)).json()["me"]["wishlist_id"] == mine.id
    assert client.post(f"/api/santa/me/{token}/opt-out").status_code == 200
    assert client.get(f"/api/santa/me/{token}").json()["me"]["status"] == "opted_out"
    guest = join(client, event, "Guesty").json()["token"]
    assert client.get(f"/api/santa/me/{guest}").json()["me"]["wishlist_id"] is None


def test_me_flags_account_holders(client, db_session):
    _, event = setup_event(db_session)
    acc = create_user(db_session, "acc2@example.com", "acc2")
    acc_token = client.post(
        f"/api/santa/join/{event.join_token}", json={"display_name": "x", "as_account": True}, headers=auth_headers(acc)
    ).json()["token"]
    guest_token = join(client, event, "Plain Guest").json()["token"]
    assert client.get(f"/api/santa/me/{acc_token}", headers=auth_headers(acc)).json()["me"]["is_account"] is True
    assert client.get(f"/api/santa/me/{guest_token}").json()["me"]["is_account"] is False


def test_signed_in_user_cannot_join_as_guest_with_email(client, db_session):
    owner, event = setup_event(db_session)
    user = create_user(db_session, "signed@example.com", "signed")
    r = client.post(
        f"/api/santa/join/{event.join_token}",
        json={"display_name": "Sig", "email": "other@example.com"},
        headers=auth_headers(user),
    )
    assert r.status_code == 400
    assert count(db_session, event) == 1


def test_signed_in_guest_join_without_email_is_allowed(client, db_session):
    owner, event = setup_event(db_session)
    user = create_user(db_session, "signed2@example.com", "signed2")
    r = client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "Sig"}, headers=auth_headers(user))
    assert r.status_code == 200


def test_account_member_cannot_set_email_but_can_set_nudges(client, db_session):
    owner, event = setup_event(db_session)
    user = create_user(db_session, "member@example.com", "member")
    r = client.post(
        f"/api/santa/join/{event.join_token}",
        json={"display_name": "x", "as_account": True},
        headers=auth_headers(user),
    )
    token = r.json()["token"]
    blocked = client.patch(f"/api/santa/me/{token}", json={"email": "someone@else.com"})
    assert blocked.status_code == 403
    cleared = client.patch(f"/api/santa/me/{token}", json={"email": None})
    assert cleared.status_code == 403
    ok = client.patch(f"/api/santa/me/{token}", json={"email_nudges": False})
    assert ok.status_code == 200
    me = client.get(f"/api/santa/me/{token}").json()["me"]
    assert me["email_locked"] is True
    assert me["email"] is None


def test_guest_can_still_set_email(client, db_session):
    owner, event = setup_event(db_session)
    token = join(client, event, "Guesty").json()["token"]
    assert client.patch(f"/api/santa/me/{token}", json={"email": "guest@example.com"}).status_code == 200
    me = client.get(f"/api/santa/me/{token}").json()["me"]
    assert me["email"] == "guest@example.com"
    assert me["email_locked"] is False


def test_member_reminders_use_account_email_even_with_old_override(db_session):
    from app.services import santa_mail

    owner, event = setup_event(db_session)
    user = create_user(db_session, "acct@example.com", "acct")
    participant = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=user.id).first()
    if participant is None:
        participant = SecretSantaParticipant(
            event_id=event.id, user_id=user.id, source="member", display_name="Acct", name_key="acct", status="in"
        )
        db_session.add(participant)
    participant.email = "old@elsewhere.com"
    db_session.commit()
    assert santa_mail._address(participant) == "acct@example.com"
