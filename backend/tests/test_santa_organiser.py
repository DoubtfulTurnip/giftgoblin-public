from datetime import datetime, timezone

from app.models.group import (
    GroupMember,
    SecretSantaEvent,
    SecretSantaExclusion,
    SecretSantaParticipant,
)
from app.models.wishlist import GuestWishlistShare
from app.services import santa
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import add_assignment, make_event, make_group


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


def draw(db, event):
    ps = [p for p in parts(db, event).values()]
    for i, p in enumerate(ps):
        add_assignment(db, event, p, ps[(i + 1) % len(ps)])
    event.status = "drawn"
    db.commit()


def test_overview_has_participants_and_no_assignment_data(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    p = parts(db_session, event)
    a, b = p["member0"], p["member1"]
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=a.id, participant_b_id=b.id))
    db_session.commit()
    draw(db_session, event)
    r = client.get(f"{base(group, event)}/overview", headers=auth_headers(owner))
    assert r.status_code == 200
    body = r.json()
    assert body["join_path"] == f"/santa/join/{event.join_token}"
    assert body["join_enabled"] is True
    assert body["event"]["status"] == "drawn"
    assert len(body["participants"]) == 3
    row = body["participants"][0]
    assert set(row) >= {"id", "display_name", "source", "status", "opened", "revealed", "has_email"}
    assert body["exclusions"][0]["a"]["display_name"] == "member0"
    assert body["exclusions"][0]["b"]["display_name"] == "member1"
    assert "progress" in body
    low = r.text.lower()
    assert "receiver" not in low
    assert "assignment" not in low
    assert "giver" not in low


def test_overview_flags(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    p = parts(db_session, event)["member0"]
    p.last_seen_at = datetime.now(timezone.utc)
    p.email = "x@example.com"
    db_session.commit()
    r = client.get(f"{base(group, event)}/overview", headers=auth_headers(owner))
    row = next(x for x in r.json()["participants"] if x["display_name"] == "member0")
    assert row["opened"] is True and row["has_email"] is True and row["revealed"] is False


def test_non_creator_gets_403_everywhere(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    h = auth_headers(others[0])
    b = base(group, event)
    pid = parts(db_session, event)["member0"].id
    calls = [
        client.get(f"{b}/overview", headers=h),
        client.patch(b, json={"name": "x"}, headers=h),
        client.post(f"{b}/participants", json={"display_name": "Gran"}, headers=h),
        client.patch(f"{b}/participants/{pid}", json={"display_name": "Q"}, headers=h),
        client.delete(f"{b}/participants/{pid}", headers=h),
        client.post(f"{b}/participants/{pid}/regenerate-link", headers=h),
        client.post(f"{b}/join-link/rotate", headers=h),
        client.patch(f"{b}/join-link", json={"join_enabled": False}, headers=h),
    ]
    assert [c.status_code for c in calls] == [403] * len(calls)


def test_unauthenticated_rejected(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    assert client.get(f"{base(group, event)}/overview").status_code in (401, 403)


def test_unknown_event_404(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    r = client.get(f"/api/groups/{group.id}/secret-santa/99999/overview", headers=auth_headers(owner))
    assert r.status_code == 404


def test_event_of_other_group_404(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    other_group = make_group(db_session, owner)
    r = client.get(f"/api/groups/{other_group.id}/secret-santa/{event.id}/overview", headers=auth_headers(owner))
    assert r.status_code == 404


def test_patch_event_details(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    r = client.patch(
        base(group, event),
        json={
            "name": "Office",
            "budget": 25,
            "currency": "GBP",
            "draw_date": "2026-12-01T10:00:00Z",
            "description": "Bring wrapping",
        },
        headers=auth_headers(owner),
    )
    assert r.status_code == 200
    db_session.expire_all()
    ev = db_session.get(SecretSantaEvent, event.id)
    assert (ev.name, ev.budget, ev.currency, ev.description) == ("Office", 25, "GBP", "Bring wrapping")
    assert ev.draw_date is not None


def test_patch_event_rejects_empty_name(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    r = client.patch(base(group, event), json={"name": "  "}, headers=auth_headers(owner))
    assert r.status_code == 422


def test_add_participant_returns_working_personal_path(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    r = client.post(
        f"{base(group, event)}/participants",
        json={"display_name": "Gran", "email": "gran@example.com"},
        headers=auth_headers(owner),
    )
    assert r.status_code == 200
    path = r.json()["personal_path"]
    assert path.startswith("/santa/me/")
    me = client.get("/api/santa" + path[len("/santa"):])
    assert me.status_code == 200
    db_session.expire_all()
    row = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, display_name="Gran").one()
    assert row.source == "organiser"
    assert row.email == "gran@example.com"


def test_add_participant_works_when_join_disabled_but_not_after_draw(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    h = auth_headers(owner)
    client.patch(f"{base(group, event)}/join-link", json={"join_enabled": False}, headers=h)
    ok = client.post(f"{base(group, event)}/participants", json={"display_name": "Gran"}, headers=h)
    assert ok.status_code == 200
    draw(db_session, event)
    late = client.post(f"{base(group, event)}/participants", json={"display_name": "Late"}, headers=h)
    assert late.status_code in (400, 409)


def test_add_participant_name_clash_and_blank(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    h = auth_headers(owner)
    assert client.post(f"{base(group, event)}/participants", json={"display_name": "MEMBER0"}, headers=h).status_code == 409
    assert client.post(f"{base(group, event)}/participants", json={"display_name": "  "}, headers=h).status_code == 422


def test_patch_participant_rename_and_email(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    h = auth_headers(owner)
    client.post(f"{base(group, event)}/participants", json={"display_name": "Gran"}, headers=h)
    row = parts(db_session, event)["Gran"]
    r = client.patch(f"{base(group, event)}/participants/{row.id}", json={"display_name": "Nana", "email": "n@example.com"}, headers=h)
    assert r.status_code == 200
    db_session.expire_all()
    row = db_session.get(SecretSantaParticipant, row.id)
    assert (row.display_name, row.name_key, row.email) == ("Nana", "nana", "n@example.com")
    clash = client.patch(f"{base(group, event)}/participants/{row.id}", json={"display_name": "member0"}, headers=h)
    assert clash.status_code == 409
    blank = client.patch(f"{base(group, event)}/participants/{row.id}", json={"display_name": " "}, headers=h)
    assert blank.status_code == 422
    same = client.patch(f"{base(group, event)}/participants/{row.id}", json={"display_name": "NANA"}, headers=h)
    assert same.status_code == 200


def test_participant_of_other_event_404(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    other_event = make_event(db_session, group, owner)
    pid = parts(db_session, other_event)["owner"].id
    h = auth_headers(owner)
    assert client.delete(f"{base(group, event)}/participants/{pid}", headers=h).status_code == 404
    assert client.patch(f"{base(group, event)}/participants/{pid}", json={"email": "a@b.co"}, headers=h).status_code == 404
    assert client.post(f"{base(group, event)}/participants/{pid}/regenerate-link", headers=h).status_code == 404


def test_delete_guest_removes_row_and_member_marks_removed(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    h = auth_headers(owner)
    client.post(f"{base(group, event)}/participants", json={"display_name": "Gran"}, headers=h)
    p = parts(db_session, event)
    assert client.delete(f"{base(group, event)}/participants/{p['Gran'].id}", headers=h).status_code == 200
    member_id = p["member0"].id
    assert client.delete(f"{base(group, event)}/participants/{member_id}", headers=h).status_code == 200
    db_session.expire_all()
    assert db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, display_name="Gran").count() == 0
    assert db_session.get(SecretSantaParticipant, member_id).status == "removed"
    santa.seed_participants(db_session, event)
    db_session.expire_all()
    assert db_session.get(SecretSantaParticipant, member_id).status == "removed"
    assert db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=others[0].id).count() == 1


def test_delete_after_draw_is_400(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    pid = parts(db_session, event)["member0"].id
    draw(db_session, event)
    r = client.delete(f"{base(group, event)}/participants/{pid}", headers=auth_headers(owner))
    assert r.status_code == 400


def test_regenerate_link_invalidates_old_token(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    h = auth_headers(owner)
    added = client.post(f"{base(group, event)}/participants", json={"display_name": "Gran"}, headers=h).json()
    old = added["personal_path"]
    pid = parts(db_session, event)["Gran"].id
    r = client.post(f"{base(group, event)}/participants/{pid}/regenerate-link", headers=h)
    assert r.status_code == 200
    new = r.json()["personal_path"]
    assert new != old
    assert client.get("/api/santa" + old[len("/santa"):]).status_code == 404
    assert client.get("/api/santa" + new[len("/santa"):]).status_code == 200


def test_join_link_rotate_and_toggle(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    h = auth_headers(owner)
    old = event.join_token
    assert client.get(f"/api/santa/join/{old}").status_code == 200
    r = client.post(f"{base(group, event)}/join-link/rotate", headers=h)
    assert r.status_code == 200
    new_path = r.json()["join_path"]
    assert old not in new_path
    assert client.get(f"/api/santa/join/{old}").status_code == 404
    assert client.get("/api/santa/join/" + new_path.rsplit("/", 1)[1]).status_code == 200
    t = client.patch(f"{base(group, event)}/join-link", json={"join_enabled": False}, headers=h)
    assert t.status_code == 200 and t.json()["join_enabled"] is False
    db_session.expire_all()
    assert db_session.get(SecretSantaEvent, event.id).join_enabled is False


def test_my_link_member_without_participant_and_repeat(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    late = create_user(db_session, "late@example.com", "late")
    from app.models.group import GroupMember
    db_session.add(GroupMember(group_id=group.id, user_id=late.id))
    db_session.commit()
    assert santa.participant_for_user(db_session, event, late) is None
    h = auth_headers(late)
    r1 = client.post(f"{base(group, event)}/my-link", headers=h)
    assert r1.status_code == 200
    p1 = r1.json()["personal_path"]
    assert client.get("/api/santa" + p1[len("/santa"):]).status_code == 200
    r2 = client.post(f"{base(group, event)}/my-link", headers=h)
    p2 = r2.json()["personal_path"]
    assert p2 != p1
    assert client.get("/api/santa" + p1[len("/santa"):]).status_code == 404
    assert client.get("/api/santa" + p2[len("/santa"):]).status_code == 200


def test_my_link_works_after_draw_for_seeded_member(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    draw(db_session, event)
    r = client.post(f"{base(group, event)}/my-link", headers=auth_headers(others[0]))
    assert r.status_code == 200
    path = r.json()["personal_path"]
    assert client.get("/api/santa" + path[len("/santa"):]).status_code == 200


def test_my_link_non_member_403(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    stranger = create_user(db_session, "s@example.com", "stranger")
    r = client.post(f"{base(group, event)}/my-link", headers=auth_headers(stranger))
    assert r.status_code == 403


def test_my_link_removed_member_403(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    p = parts(db_session, event)["member0"]
    p.status = "removed"
    db_session.commit()
    r = client.post(f"{base(group, event)}/my-link", headers=auth_headers(others[0]))
    assert r.status_code == 403


def test_create_event_seeds_participants_and_join_token(client, db_session):
    owner = create_user(db_session, "o@example.com", "own")
    member = create_user(db_session, "mm@example.com", "mem")
    group = make_group(db_session, owner, [member])
    r = client.post(
        f"/api/groups/{group.id}/secret-santa",
        data={"name": "Fam", "budget": "10", "currency": "EUR", "description": "hi", "draw_date": "2026-12-01T12:00:00Z"},
        headers=auth_headers(owner),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["currency"] == "EUR"
    db_session.expire_all()
    ev = db_session.get(SecretSantaEvent, body["id"])
    assert ev.join_token and len(ev.join_token) >= 32
    assert ev.description == "hi" and ev.draw_date is not None
    assert db_session.query(SecretSantaParticipant).filter_by(event_id=ev.id).count() == 2


def test_create_event_currency_defaults_to_preferred_then_usd(client, db_session):
    owner = create_user(db_session, "o@example.com", "own")
    group = make_group(db_session, owner)
    h = auth_headers(owner)
    r = client.post(f"/api/groups/{group.id}/secret-santa", data={"name": "A"}, headers=h)
    assert r.json()["currency"] == "USD"
    owner.preferred_currency = "NZD"
    db_session.commit()
    r = client.post(f"/api/groups/{group.id}/secret-santa", data={"name": "B"}, headers=h)
    assert r.json()["currency"] == "NZD"
    r = client.post(f"/api/groups/{group.id}/secret-santa", data={"name": "C", "currency": "GBP"}, headers=h)
    assert r.json()["currency"] == "GBP"


def test_owner_guest_share_list_hides_santa_shares(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    wl = create_wishlist(db_session, owner.id)
    p = parts(db_session, event)
    receiver = p["owner"]
    santa.set_shared_wishlists(db_session, receiver, [wl.id])
    db_session.commit()
    santa.create_santa_wishlist_shares(db_session, p["member0"], receiver)
    h = auth_headers(owner)
    normal = client.post(f"/api/lists/{wl.id}/guest-shares", data={"label": "Nan"}, headers=h)
    assert normal.status_code in (200, 201)
    assert db_session.query(GuestWishlistShare).filter_by(wishlist_id=wl.id).count() == 2
    r = client.get(f"/api/lists/{wl.id}/guest-shares", headers=h)
    assert r.status_code == 200
    labels = [s["label"] for s in r.json()]
    assert labels == ["Nan"]


def _row(client, group, event, owner, name):
    r = client.get(f"{base(group, event)}/overview", headers=auth_headers(owner))
    assert r.status_code == 200
    return next(x for x in r.json()["participants"] if x["display_name"] == name)


def test_overview_shows_typed_email_only(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    g, _ = santa.join_as_guest(db_session, event, "Gina", "gina@example.com", None, None)
    santa.join_as_guest(db_session, event, "Noemail", None, None, None)
    acct = create_user(db_session, "acct@example.com", "acct")
    g.user_id = acct.id
    g.email = None
    db_session.commit()
    assert _row(client, group, event, owner, "Gina")["email"] is None
    assert _row(client, group, event, owner, "Noemail")["email"] is None
    g.email = "typed@example.com"
    db_session.commit()
    row = _row(client, group, event, owner, "Gina")
    assert row["email"] == "typed@example.com"
    assert "acct@example.com" not in str(row)


def test_overview_account_username_only_for_group_members(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    member = create_user(db_session, "late@example.com", "latemember")
    db_session.add(GroupMember(group_id=group.id, user_id=member.id))
    db_session.commit()
    outsider = create_user(db_session, "out@example.com", "outsider")
    a, _ = santa.join_as_guest(db_session, event, "Linked", "late@example.com", None, None)
    b, _ = santa.join_as_guest(db_session, event, "Outside", "out@example.com", None, None)
    santa.join_as_guest(db_session, event, "Free", "free@example.com", None, None)
    a.user_id = member.id
    b.user_id = outsider.id
    db_session.commit()
    assert _row(client, group, event, owner, "Linked")["account"] == {"username": "latemember"}
    assert _row(client, group, event, owner, "Outside")["account"] == {"username": None}
    assert _row(client, group, event, owner, "Free")["account"] is None
    assert "outsider" not in client.get(f"{base(group, event)}/overview", headers=auth_headers(owner)).text


def test_overview_new_fields_still_403_for_non_creator(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    assert client.get(f"{base(group, event)}/overview", headers=auth_headers(others[0])).status_code == 403


def test_link_accounts_links_matching_guests(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    santa.join_as_guest(db_session, event, "Lately", "late@example.com", None, None)
    acct = create_user(db_session, "late@example.com", "late")
    santa.join_as_guest(db_session, event, "Nobody", "nobody@example.com", None, None)
    santa.join_as_guest(db_session, event, "Noemail", None, None, None)
    url = f"{base(group, event)}/link-accounts"
    r = client.post(url, headers=auth_headers(owner))
    assert r.status_code == 200 and r.json() == {"linked": 1}
    assert parts(db_session, event)["Lately"].user_id == acct.id
    assert client.post(url, headers=auth_headers(owner)).json() == {"linked": 0}


def test_link_accounts_works_after_draw(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    santa.join_as_guest(db_session, event, "Lately", "late@example.com", None, None)
    acct = create_user(db_session, "late@example.com", "late")
    draw(db_session, event)
    r = client.post(f"{base(group, event)}/link-accounts", headers=auth_headers(owner))
    assert r.json() == {"linked": 1}
    assert parts(db_session, event)["Lately"].user_id == acct.id


def test_link_accounts_creator_only_and_scoped(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    assert client.post(f"{base(group, event)}/link-accounts", headers=auth_headers(others[0])).status_code == 403
    other_group = make_group(db_session, owner)
    r = client.post(f"/api/groups/{other_group.id}/secret-santa/{event.id}/link-accounts", headers=auth_headers(owner))
    assert r.status_code == 404
