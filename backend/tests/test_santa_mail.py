import pytest

from app.models.group import SecretSantaAssignment, SecretSantaParticipant
from app.core import mailer
from app.services import santa, santa_mail
from tests.conftest import auth_headers, create_user
from tests.santa_helpers import make_event, make_group


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    calls = []

    def fake(to, subject, text_body, html_body=None):
        calls.append({"to": to, "subject": subject, "text": text_body, "html": html_body})
        return True

    monkeypatch.setattr("app.core.mailer.send_email", fake)
    monkeypatch.setattr(santa_mail, "_dispatch", lambda fn, *args: fn(*args))
    monkeypatch.setattr(santa_mail, "email_enabled", lambda: True)
    return calls


def setup(db, members=1, **kw):
    owner = create_user(db, "owner@example.com", "owner")
    others = [create_user(db, f"m{i}@example.com", f"member{i}") for i in range(members)]
    group = make_group(db, owner, others)
    event = make_event(db, group, owner, **kw)
    return owner, others, group, event


def base(group, event):
    return f"/api/groups/{group.id}/secret-santa/{event.id}"


def parts(db, event):
    db.expire_all()
    return {p.display_name: p for p in db.query(SecretSantaParticipant).filter_by(event_id=event.id)}


def guest(db, event, name, email=None, **kw):
    p, token = santa.join_as_guest(db, event, name, email, None, None)
    for k, v in kw.items():
        setattr(p, k, v)
    db.commit()
    return p, token


def draw(client, group, event, owner):
    return client.post(f"{base(group, event)}/draw", headers=auth_headers(owner))


def nudge(client, group, event, user, kind):
    return client.post(f"{base(group, event)}/nudge", json={"kind": kind}, headers=auth_headers(user))


def drawn(client, db, **kw):
    owner, others, group, event = setup(db, members=1, **kw)
    guest(db, event, "Gina", "gina@example.com")
    guest(db, event, "Gus", "gus@example.com")
    assert draw(client, group, event, owner).status_code == 200
    return owner, group, event


def test_draw_done_goes_to_everyone_with_an_address(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    assert sorted(c["to"] for c in sent) == [
        "gina@example.com", "gus@example.com", "m0@example.com", "owner@example.com",
    ]


def test_draw_done_skips_no_email_and_nudges_off(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    guest(db_session, event, "Noemail")
    guest(db_session, event, "Muted", "muted@example.com", email_nudges=False)
    guest(db_session, event, "Gina", "gina@example.com")
    assert draw(client, group, event, owner).status_code == 200
    assert sorted(c["to"] for c in sent) == ["gina@example.com", "owner@example.com"]


def test_draw_done_has_no_names_or_links_and_both_bodies(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    assert len(sent) == 4
    names = ["Gina", "Gus", "member0", "owner"]
    for c in sent:
        assert c["html"]
        assert "<" not in c["text"]
        assert "/santa/me/" not in c["text"] + c["html"] + c["subject"]
        assert "/santa/me" not in c["text"] + c["html"]
        assert "Secret Santa" in c["subject"] and "—" not in c["subject"]
        assert event.name in c["subject"]
    for c in sent:
        assert "Gina" not in c["text"] + c["html"] or c["to"] == "gina@example.com"
    # receivers are never named: only the recipient's own greeting may appear
    for c in sent:
        own = {"gina@example.com": "Gina", "gus@example.com": "Gus", "m0@example.com": "member0",
               "owner@example.com": "owner"}.get(c["to"])
        for n in names:
            if n != own:
                assert n not in c["text"] + c["html"], (c["to"], n)


def test_draw_done_shows_budget_with_currency(client, db_session, sent):
    drawn(client, db_session, budget=100.0, currency="NZD")
    assert sent
    for c in sent:
        assert "$100.00 NZD" in c["text"]
        assert "100.0." not in c["text"]


def test_draw_done_budget_other_currencies():
    from app.services.santa_mail import _money

    assert _money(25, "gbp") == "\u00a325.00 GBP"
    assert _money(1234.5, "NZD") == "$1,234.50 NZD"
    assert _money(30, "JPY") == "JPY 30.00"
    assert _money(30, None) == "$30.00 USD"


def test_shared_address_gets_one_mail_each(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    guest(db_session, event, "Mum", "family@example.com")
    guest(db_session, event, "Dad", "family@example.com")
    assert draw(client, group, event, owner).status_code == 200
    assert [c["to"] for c in sent].count("family@example.com") == 2
    assert len(sent) == 3


def test_html_is_escaped(db_session, sent):
    owner, others, group, event = setup(db_session, members=0, name="<b>x</b> party")
    p, _ = guest(db_session, event, "<b>x</b>", "x@example.com")
    santa_mail.send_join_confirmation(p)
    assert "<b>x</b>" not in sent[0]["html"]
    assert "&lt;b&gt;x&lt;/b&gt;" in sent[0]["html"]


def test_join_confirmation_has_no_link(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    r = client.post(
        f"/api/santa/join/{event.join_token}",
        json={"display_name": "Zed", "email": "z@example.com"},
    )
    assert r.status_code == 200
    token = r.json()["token"]
    assert len(sent) == 1
    c = sent[0]
    assert c["to"] == "z@example.com" and c["html"]
    assert event.name in c["text"]
    blob = c["text"] + c["html"] + c["subject"]
    assert "/santa/" not in blob and "/groups/" not in blob and token not in blob
    assert "http" not in c["text"]


def test_join_without_email_sends_nothing(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    assert client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "Zed"}).status_code == 200
    assert sent == []


def test_join_survives_mail_failure(client, db_session, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("smtp down")

    monkeypatch.setattr("app.core.mailer.send_email", boom)
    owner, others, group, event = setup(db_session, members=0)
    r = client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "Zed", "email": "z@example.com"})
    assert r.status_code == 200


def test_personal_link_only_via_email_link_route(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    r = client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "Zed", "email": "z@example.com"})
    token = r.json()["token"]
    assert sent and all("/santa/me/" not in c["text"] + c["html"] for c in sent)
    sent.clear()
    r = client.post(f"/api/santa/me/{token}/email-link")
    assert r.status_code == 200 and r.json() == {"sent": True}
    assert len(sent) == 1
    c = sent[0]
    assert c["to"] == "z@example.com" and c["html"] and "<" not in c["text"]
    assert f"/santa/me/{token}" in c["text"] and f"/santa/me/{token}" in c["html"]
    assert "inbox" in c["text"]


def test_email_link_needs_an_email(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    token = client.post(f"/api/santa/join/{event.join_token}", json={"display_name": "Zed"}).json()["token"]
    r = client.post(f"/api/santa/me/{token}/email-link")
    assert r.status_code == 400 and r.json()["detail"] == "Add an email address first."
    assert sent == []


def test_draw_survives_mail_failure(client, db_session, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("smtp down")

    monkeypatch.setattr("app.core.mailer.send_email", boom)
    owner, others, group, event = setup(db_session, members=1)
    assert draw(client, group, event, owner).status_code == 200
    db_session.expire_all()
    assert db_session.query(SecretSantaAssignment).filter_by(event_id=event.id).count() == 2


def test_gift_reminder_goes_to_everyone_and_hypes_the_surprise(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    sent.clear()
    r = nudge(client, group, event, owner, "gift_reminder")
    assert r.status_code == 200 and r.json() == {"sent": 4, "skipped": 0}
    text = " ".join(c["text"] for c in sent).lower()
    assert "surprise" in text and "purchased" not in text and "mark" not in text


def test_gift_reminder_can_only_be_sent_once_a_week(client, db_session, sent):
    from datetime import timedelta

    owner, group, event = drawn(client, db_session)
    sent.clear()
    assert nudge(client, group, event, owner, "gift_reminder").status_code == 200
    count = len(sent)
    r = nudge(client, group, event, owner, "gift_reminder")
    assert r.status_code == 429 and "another" in r.json()["detail"]
    assert len(sent) == count
    db_session.expire_all()
    db_session.get(type(event), event.id).gift_reminder_sent_at -= timedelta(days=8)
    db_session.commit()
    assert nudge(client, group, event, owner, "gift_reminder").status_code == 200


def test_nudge_not_opened_skips_seen(client, db_session, sent):
    from datetime import datetime, timezone

    owner, others, group, event = setup(db_session, members=0)
    guest(db_session, event, "Gina", "gina@example.com", last_seen_at=datetime.now(timezone.utc))
    guest(db_session, event, "Gus", "gus@example.com")
    guest(db_session, event, "Noemail")
    guest(db_session, event, "Muted", "m@example.com", email_nudges=False)
    sent.clear()
    r = nudge(client, group, event, owner, "not_opened")
    assert r.status_code == 200
    assert r.json() == {"sent": 1, "skipped": 2}
    assert sorted(c["to"] for c in sent) == ["gus@example.com"]
    for c in sent:
        assert c["html"] and "<" not in c["text"] and "/santa/me/" not in c["text"] + c["html"]


def test_not_opened_never_mails_account_holders(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=1)
    sent.clear()
    r = nudge(client, group, event, owner, "not_opened")
    assert r.status_code == 200 and r.json() == {"sent": 0, "skipped": 0}
    assert sent == []


def test_not_opened_rejected_when_complete(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    event.status = "complete"
    db_session.commit()
    assert nudge(client, group, event, owner, "not_opened").status_code == 400
    assert sent == []


def test_nudge_draw_done_resends(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    sent.clear()
    r = nudge(client, group, event, owner, "draw_done")
    assert r.status_code == 200 and r.json() == {"sent": 4, "skipped": 0}


def test_nudge_wrong_state_is_400(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    assert nudge(client, group, event, owner, "gift_reminder").status_code == 400
    assert nudge(client, group, event, owner, "draw_done").status_code == 400
    assert sent == []


def test_nudge_rejects_unknown_kind(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    assert nudge(client, group, event, owner, "bogus").status_code == 422


def test_nudge_non_creator_is_403(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    sent.clear()
    member = create_user(db_session, "m0b@example.com", "mb")
    r = nudge(client, group, event, member, "not_opened")
    assert r.status_code == 403
    assert sent == []


def test_nudge_event_outside_group_is_404(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    other_group = make_group(db_session, owner)
    r = client.post(
        f"/api/groups/{other_group.id}/secret-santa/{event.id}/nudge",
        json={"kind": "not_opened"},
        headers=auth_headers(owner),
    )
    assert r.status_code == 404




def test_unconfigured_smtp_is_a_quiet_skip(db_session, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(santa_mail, "_dispatch", lambda fn, *a: fn(*a))
    monkeypatch.setattr("app.core.mailer._load_config", lambda: type("C", (), {"enabled": False})())
    results = []
    real = mailer.send_email_detailed
    monkeypatch.setattr(
        "app.core.mailer.send_email_detailed", lambda *a, **k: results.append(real(*a, **k)) or results[-1]
    )
    owner, others, group, event = setup(db_session, members=1)
    event.status = "drawn"
    db_session.commit()
    out = santa_mail.send_draw_done(db_session, event)
    assert out == {"sent": 2, "skipped": 0}
    assert results and all(ok is False for ok, _ in results)


def _nudge_url(group_id, event_id):
    return f"/api/groups/{group_id}/secret-santa/{event_id}/nudge"


def test_nudge_limit_ignores_id_padding(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    h = auth_headers(owner)
    for _ in range(5):
        assert client.post(_nudge_url(group.id, event.id), json={"kind": "not_opened"}, headers=h).status_code == 200
    padded = _nudge_url(f"{group.id:04d}", f"{event.id:04d}")
    assert client.post(padded, json={"kind": "not_opened"}, headers=h).status_code == 429
    assert client.post(_nudge_url(group.id, event.id), json={"kind": "not_opened"}, headers=h).status_code == 429


def test_nudge_limit_is_per_caller(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    url = _nudge_url(group.id, event.id)
    for _ in range(6):
        assert client.post(url, json={"kind": "not_opened"}, headers=auth_headers(others[0])).status_code in (403, 429)
    assert client.post(url, json={"kind": "not_opened"}, headers=auth_headers(owner)).status_code == 200


def test_every_email_greets_by_typed_name(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    g, token = guest(db_session, event, "Gina", "gina@example.com")
    assert draw(client, group, event, owner).status_code == 200
    for kind in ("gift_reminder", "draw_done"):
        assert nudge(client, group, event, owner, kind).status_code == 200
    santa_mail.send_join_confirmation(g)
    santa_mail.send_personal_link(g, token)
    mine = [c for c in sent if c["to"] == "gina@example.com"]
    assert len(mine) >= 5
    for c in mine:
        assert c["text"].split("\n\n")[1] == "Hi Gina,"
        assert "Hi Gina," in c["html"]


def test_not_opened_nudge_greets_by_name(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    guest(db_session, event, "Gus", "gus@example.com")
    assert nudge(client, group, event, owner, "not_opened").status_code == 200
    c = next(c for c in sent if c["to"] == "gus@example.com")
    assert c["text"].split("\n\n")[1] == "Hi Gus,"


def test_greeting_name_is_escaped(db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    p, _ = guest(db_session, event, "<b>x</b>", "x@example.com")
    santa_mail.send_join_confirmation(p)
    assert "Hi &lt;b&gt;x&lt;/b&gt;," in sent[0]["html"]
    assert "Hi <b>x</b>," not in sent[0]["html"]


def test_linked_guest_greeted_by_typed_name_not_account(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=0)
    acct = create_user(db_session, "acct@example.com", "acctuser")
    acct.full_name = "Account Person"
    db_session.commit()
    g, _ = guest(db_session, event, "Typed Name", "typed@example.com", user_id=acct.id)
    santa_mail.send_join_confirmation(g)
    assert "Hi Typed Name," in sent[0]["text"]
    assert "Account Person" not in sent[0]["text"]


def test_organiser_can_email_a_guest_a_new_link(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    gina = next(p for p in event.participants if p.display_name == "Gina")
    old_hash = gina.token_hash
    sent.clear()
    r = client.post(f"{base(group, event)}/participants/{gina.id}/email-link", headers=auth_headers(owner))
    assert r.status_code == 200 and r.json() == {"sent": True}
    assert [c["to"] for c in sent] == ["gina@example.com"]
    assert "/santa/me/" in sent[0]["html"]
    db_session.expire_all()
    assert gina.token_hash != old_hash


def test_email_link_rules(client, db_session, sent):
    owner, others, group, event = setup(db_session, members=1)
    guest(db_session, event, "Noemail")
    p = parts(db_session, event)
    h = auth_headers(owner)
    url = lambda pid: f"{base(group, event)}/participants/{pid}/email-link"
    assert client.post(url(p["Noemail"].id), headers=h).status_code == 400
    assert client.post(url(p["member0"].id), headers=h).status_code == 400
    assert client.post(url(p["Noemail"].id), headers=auth_headers(others[0])).status_code == 403
    assert sent == []


def test_draw_email_sends_members_to_events_not_organiser_page(client, db_session, sent):
    owner, group, event = drawn(client, db_session)
    member = next(c for c in sent if c["to"] == "m0@example.com")
    organiser = next(c for c in sent if c["to"] == "owner@example.com")
    deep_link = f"/santa/open/{group.id}/{event.id}"
    assert deep_link in member["html"] and deep_link in organiser["html"]


def about_setup(client, db):
    owner, others, group, event = setup(db, members=0)
    giver, _ = guest(db, event, "Gina", "gina@example.com")
    giftee, token = guest(db, event, "Gus", "gus@example.com")
    from tests.santa_helpers import add_assignment

    add_assignment(db, event, giver, giftee)
    event.status = "drawn"
    db.commit()
    return event, giver, giftee, token


def patch_about(client, token, **about):
    return client.patch(f"/api/santa/me/{token}", json={"about": about})


def test_santa_told_when_giftee_updates_about_me(client, db_session, sent):
    event, giver, giftee, token = about_setup(client, db_session)
    assert patch_about(client, token, likes="Tea").status_code == 200
    assert [c["to"] for c in sent] == ["gina@example.com"]
    assert "Gus" not in sent[0]["text"] and "Gus" not in sent[0]["subject"]
    assert "personal page" in sent[0]["text"]


def test_about_notice_is_rate_limited_and_needs_a_change(client, db_session, sent):
    event, giver, giftee, token = about_setup(client, db_session)
    patch_about(client, token, likes="Tea")
    patch_about(client, token, likes="Tea and cake")
    assert len(sent) == 1
    db_session.expire_all()
    from datetime import timedelta

    p = db_session.get(SecretSantaParticipant, giftee.id)
    p.about_notified_at = p.about_notified_at - timedelta(hours=2)
    db_session.commit()
    patch_about(client, token, likes="Tea and cake")
    assert len(sent) == 1
    patch_about(client, token, likes="Coffee")
    assert len(sent) == 2


def test_about_notice_only_while_drawn(client, db_session, sent):
    event, giver, giftee, token = about_setup(client, db_session)
    event.status = "pending"
    db_session.commit()
    patch_about(client, token, likes="Tea")
    assert sent == []
    event.status = "drawn"
    db_session.commit()
    patch_about(client, token, likes="Coffee")
    assert len(sent) == 1


def test_account_santa_gets_notification_and_link(client, db_session, sent):
    from app.models.notification import Notification
    from tests.santa_helpers import add_assignment

    owner, others, group, event = setup(db_session, members=1)
    giftee, token = guest(db_session, event, "Gus", "gus@example.com")
    giver = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=others[0].id).one()
    add_assignment(db_session, event, giver, giftee)
    event.status = "drawn"
    db_session.commit()
    patch_about(client, token, notes="No wool")
    assert db_session.query(Notification).filter_by(user_id=others[0].id).count() == 1
    assert [c["to"] for c in sent] == ["m0@example.com"]
    assert f"/santa/open/{group.id}/{event.id}" in sent[0]["html"]
    assert db_session.query(Notification).filter_by(user_id=others[0].id).one().link == f"/santa/open/{group.id}/{event.id}"
