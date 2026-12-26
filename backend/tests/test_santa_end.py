from datetime import datetime, timezone
import pytest
from app.models.group import SecretSantaAssignment, SecretSantaEvent, SecretSantaParticipant
from app.models.wishlist import GuestWishlistShare
from app.services import santa, santa_mail
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import make_event, make_group


def test_manual_end_preserves_history_and_rejects_reveals(client, db_session, monkeypatch):
    monkeypatch.setattr(santa_mail, "send_draw_done", lambda *_: None)
    owner = create_user(db_session, "owner@example.com", "owner")
    member = create_user(db_session, "member@example.com", "member")
    group = make_group(db_session, owner, [member])
    event = make_event(db_session, group, owner)
    eid = event.id
    url = f"/api/groups/{group.id}/secret-santa/{eid}"
    assert client.post(url + "/end", headers=auth_headers(member)).status_code == 403
    assert client.post(url + "/draw", headers=auth_headers(owner)).status_code == 200
    db_session.expire_all()
    giver = santa.participant_for_user(db_session, event, owner)
    token = santa.regenerate_token(db_session, giver)
    wl = create_wishlist(db_session, member.id)
    share = GuestWishlistShare(wishlist_id=wl.id, token="test-private-link", secret_santa_participant_id=giver.id, is_active=True)
    db_session.add(share)
    db_session.commit()
    assert client.post(url + "/end", headers=auth_headers(owner)).json()["status"] == "ended"
    db_session.expire_all()
    ended_at = db_session.get(SecretSantaEvent, eid).ended_at
    assert ended_at is not None
    assert db_session.query(SecretSantaAssignment).filter_by(event_id=eid).count() == 2
    assert db_session.query(SecretSantaParticipant).filter_by(event_id=eid).count() == 2
    assert not db_session.get(GuestWishlistShare, share.id).is_active
    assert client.post(url + "/end", headers=auth_headers(owner)).status_code == 200
    db_session.expire_all()
    assert db_session.get(SecretSantaEvent, eid).ended_at == ended_at
    assert client.post(url + "/draw", headers=auth_headers(owner)).status_code == 400
    assert client.patch(url, headers=auth_headers(owner), json={"name": "Changed"}).status_code == 409
    assert client.post(url + "/nudge", headers=auth_headers(owner), json={"kind": "gift_reminder"}).status_code == 409
    assert client.post(f"/api/santa/me/{token}/reveal").status_code == 409
    assert client.patch(f"/api/santa/me/{token}", json={"display_name": "Changed"}).status_code == 409
    overview = client.get(url + "/overview", headers=auth_headers(owner)).json()
    assert overview["join_path"] is None and overview["notify_count"] == 0 and "assignments" not in overview
    assert client.get(f"/api/santa/me/{token}").json()["assignment"]["state"] == "none"


def test_scheduled_end_local_christmas_and_opt_out(db_session):
    now = datetime(2026, 12, 25, 10, 59, tzinfo=timezone.utc)
    deadline, tz = santa.christmas_deadline(2026, "Pacific/Auckland", now)
    assert deadline == datetime(2026, 12, 25, 11, tzinfo=timezone.utc)
    assert tz == "Pacific/Auckland"
    owner = create_user(db_session, "owner@example.com", "owner")
    group = make_group(db_session, owner)
    scheduled = make_event(db_session, group, owner, auto_end_at=deadline, auto_end_timezone=tz)
    manual = make_event(db_session, group, owner)
    assert santa.close_due_events(db_session, now) == 0
    assert santa.close_due_events(db_session, deadline) == 1
    assert santa.close_due_events(db_session, deadline) == 0
    db_session.expire_all()
    assert scheduled.status == "ended" and manual.status == "pending"
    with pytest.raises(santa.SantaError):
        santa.christmas_deadline(2026, "Pacific/Auckland", deadline)


def test_create_and_edit_christmas_schedule(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    owner.timezone = "Pacific/Auckland"
    db_session.commit()
    group = make_group(db_session, owner)
    prefix = f"/api/groups/{group.id}/secret-santa"
    year = datetime.now(timezone.utc).year + 1
    headers = auth_headers(owner)
    result = client.post(prefix, headers=headers, data={"name":"Christmas","auto_end_year":str(year)})
    assert result.status_code == 200, result.text
    event = db_session.get(SecretSantaEvent,result.json()["id"])
    assert event.auto_end_timezone == "Pacific/Auckland"
    assert event.auto_end_at.year == year
    assert event.auto_end_at.month == 12 and event.auto_end_at.day == 25 and event.auto_end_at.hour == 11
    changed = client.patch(f"{prefix}/{event.id}", headers=headers, json={"auto_end_year":None})
    assert changed.status_code == 200 and changed.json()["auto_end_at"] is None
    bad = client.patch(f"{prefix}/{event.id}", headers=headers, json={"auto_end_year":year-10})
    assert bad.status_code == 422
