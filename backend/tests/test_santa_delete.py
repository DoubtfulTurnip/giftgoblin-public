import pytest

from app.models.group import SecretSantaOptOut, SecretSantaAssignment, SecretSantaEvent, SecretSantaExclusion, SecretSantaParticipant
from app.models.wishlist import GuestWishlistShare
from app.services import santa, santa_mail
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import make_event, make_group


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    calls = []

    def fake(to, subject, text_body, html_body=None):
        calls.append({"to": to, "subject": subject, "text": text_body, "html": html_body})
        return True

    monkeypatch.setattr("app.core.mailer.send_email", fake)
    monkeypatch.setattr(santa_mail, "_dispatch", lambda fn, *args: fn(*args))
    return calls


def setup(db, members=1, **kw):
    owner = create_user(db, "owner@example.com", "owner")
    others = [create_user(db, f"m{i}@example.com", f"member{i}") for i in range(members)]
    group = make_group(db, owner, others)
    event = make_event(db, group, owner, **kw)
    return owner, others, group, event


def url(group, event, query=""):
    return f"/api/groups/{group.id}/secret-santa/{event.id}{query}"


def guest(db, event, name, email=None, **kw):
    p, _ = santa.join_as_guest(db, event, name, email, None, None)
    for k, v in kw.items():
        setattr(p, k, v)
    db.commit()
    return p


def drawn(client, db, sent, extras=False, **kw):
    owner, others, group, event = setup(db, members=1, **kw)
    guest(db, event, "Gina", "gina@example.com")
    guest(db, event, "Gus", "gus@example.com")
    if extras:
        guest(db, event, "Nomail")
        guest(db, event, "Gone", "gone@example.com", status="opted_out")
    r = client.post(f"{url(group, event)}/draw", headers=auth_headers(owner))
    assert r.status_code == 200
    sent.clear()
    return owner, others, group, event


def test_delete_after_draw_removes_everything(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent)
    eid = event.id
    first = db_session.query(SecretSantaParticipant).filter_by(event_id=eid).first()
    second = db_session.query(SecretSantaParticipant).filter_by(event_id=eid).all()[1]
    db_session.add(SecretSantaExclusion(event_id=eid, participant_a_id=first.id, participant_b_id=second.id))
    db_session.commit()
    assert db_session.query(SecretSantaAssignment).filter_by(event_id=eid).count() > 0
    r = client.delete(url(group, event), headers=auth_headers(owner))
    assert r.status_code == 200 and r.json() == {"message": "Event deleted"}
    db_session.expire_all()
    assert db_session.get(SecretSantaEvent, eid) is None
    for model in (SecretSantaParticipant, SecretSantaAssignment, SecretSantaExclusion):
        assert db_session.query(model).filter_by(event_id=eid).count() == 0


def test_delete_complete_event(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent)
    event.status = "complete"
    db_session.commit()
    assert client.delete(url(group, event), headers=auth_headers(owner)).status_code == 200


def test_legacy_call_before_draw_still_works_and_sends_nothing(client, db_session, sent):
    owner, others, group, event = setup(db_session)
    assert client.delete(url(group, event), headers=auth_headers(owner)).status_code == 200
    assert sent == []


@pytest.mark.parametrize("query", ["", "?notify=false"])
def test_no_email_without_notify(client, db_session, sent, query):
    owner, others, group, event = drawn(client, db_session, sent)
    assert client.delete(url(group, event, query), headers=auth_headers(owner)).status_code == 200
    assert sent == []


def test_notify_sends_one_mail_per_active_participant_with_address(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent, extras=True)
    r = client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    assert r.status_code == 200
    assert sorted(c["to"] for c in sent) == [
        "gina@example.com", "gus@example.com", "m0@example.com", "owner@example.com",
    ]
    for c in sent:
        assert c["subject"] == f"Secret Santa cancelled: {event.name}"
        assert "has cancelled" in c["text"]
        assert "The draw has been cancelled, so you no longer need to buy a gift for your match." in c["text"]
        assert "/santa/me/" not in c["text"] + c["html"]
        assert "/secret-santa/" not in c["text"] + c["html"]


def test_notify_bodies_have_no_other_names(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent)
    own = {"gina@example.com": "Gina", "gus@example.com": "Gus", "m0@example.com": "member0", "owner@example.com": "owner"}
    client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    assert len(sent) == 4
    for c in sent:
        body = (c["text"] + c["html"]).replace(f"Hi {own[c['to']]},", "")
        for n in ("Gina", "Gus", "member0"):
            if n != own[c["to"]]:
                assert n not in body, (c["to"], n)


def test_notify_before_draw_wording(client, db_session, sent):
    owner, others, group, event = setup(db_session)
    guest(db_session, event, "Gina", "gina@example.com")
    client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    assert len(sent) == 3
    for c in sent:
        assert "No draw will take place." in c["text"]
        assert "buy a gift" not in c["text"]


def test_notify_does_not_dedupe_and_ignores_reminder_preference(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    guest(db_session, event, "Mum", "family@example.com", email_nudges=False)
    guest(db_session, event, "Dad", "family@example.com")
    client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    assert [c["to"] for c in sent].count("family@example.com") == 2


def test_notify_uses_organiser_display_name_and_escapes(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0, name="<b>x</b> party")
    owner.full_name = "Olive <i>Owner</i>"
    db_session.commit()
    guest(db_session, event, "<b>g</b>", "g@example.com")
    client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    to_guest = next(c for c in sent if c["to"] == "g@example.com")
    assert "Hi <b>g</b>," in to_guest["text"]
    assert "Olive <i>Owner</i>" in to_guest["text"]
    assert "<b>g</b>" not in to_guest["html"] and "&lt;b&gt;g&lt;/b&gt;" in to_guest["html"]
    assert "<b>x</b>" not in to_guest["html"] and "<i>Owner</i>" not in to_guest["html"]


def test_failing_send_does_not_break_delete(client, db_session, sent, monkeypatch):
    owner, others, group, event = drawn(client, db_session, sent)
    eid = event.id

    def boom(fn, *a):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(santa_mail, "_dispatch", boom)
    r = client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner))
    assert r.status_code == 200
    db_session.expire_all()
    assert db_session.get(SecretSantaEvent, eid) is None


def test_failing_build_does_not_break_delete(client, db_session, sent, monkeypatch):
    owner, others, group, event = drawn(client, db_session, sent)
    monkeypatch.setattr(santa_mail, "build_cancellation_messages", lambda *a: 1 / 0)
    assert client.delete(url(group, event, "?notify=true"), headers=auth_headers(owner)).status_code == 200


def test_non_creator_is_403(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent)
    r = client.delete(url(group, event, "?notify=true"), headers=auth_headers(others[0]))
    assert r.status_code == 403
    assert db_session.get(SecretSantaEvent, event.id) is not None and sent == []


def test_event_in_other_group_is_404(client, db_session):
    owner, others, group, event = setup(db_session)
    other_group = make_group(db_session, owner)
    assert client.delete(url(other_group, event), headers=auth_headers(owner)).status_code == 404


def test_delete_deactivates_wishlist_shares_after_draw(client, db_session, sent):
    owner, others, group, event = drawn(client, db_session, sent)
    p = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=others[0].id).first()
    wl = create_wishlist(db_session, owner.id)
    share = GuestWishlistShare(wishlist_id=wl.id, token="tokx", secret_santa_participant_id=p.id)
    db_session.add(share)
    db_session.commit()
    sid = share.id
    assert client.delete(url(group, event), headers=auth_headers(owner)).status_code == 200
    db_session.expire_all()
    row = db_session.get(GuestWishlistShare, sid)
    assert row is None or row.is_active is False


def test_overview_notify_count(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    guest(db_session, event, "Gina", "gina@example.com")
    guest(db_session, event, "Nomail")
    guest(db_session, event, "Gone", "gone@example.com", status="opted_out")
    r = client.get(f"{url(group, event)}/overview", headers=auth_headers(owner))
    assert r.status_code == 200
    assert r.json()["notify_count"] == 3


def test_opt_out_rows_do_not_block_delete(client, db_session):
    owner, others, group, event = setup(db_session)
    db_session.add(SecretSantaOptOut(event_id=event.id, user_id=others[0].id))
    db_session.commit()
    eid = event.id
    assert client.delete(url(group, event), headers=auth_headers(owner)).status_code == 200
    db_session.expire_all()
    assert db_session.get(SecretSantaEvent, eid) is None


def test_delete_is_rate_limited_per_caller(client, db_session):
    owner, others, group, event = setup(db_session)
    h = auth_headers(owner)
    codes = [client.delete(url(group, event), headers=h).status_code for _ in range(11)]
    assert codes[0] == 200 and 429 not in codes[:10] and codes[10] == 429
    assert client.delete(url(group, event), headers=auth_headers(others[0])).status_code != 429
