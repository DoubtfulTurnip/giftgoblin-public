import sqlalchemy as sa

from app.models.group import SecretSantaParticipant
from app.services import santa
from app.services.santa_backfill import link_participants_by_email
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import make_event, make_group
from tests.test_santa_public import join


def setup(db, members=()):
    owner = create_user(db, "owner@example.com", "owner")
    group = make_group(db, owner, members)
    event = make_event(db, group, owner)
    return owner, group, event


def part(db, name):
    db.expire_all()
    return db.query(SecretSantaParticipant).filter_by(display_name=name).one()


def test_guest_join_links_matching_user(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    r = join(client, event, "Annie", email="ann@example.com")
    assert r.status_code == 200
    p = part(db_session, "Annie")
    assert p.user_id == u.id
    assert p.source == "guest"
    assert p.email == "ann@example.com"
    assert p.token_hash == santa.hash_token(r.json()["token"])


def test_case_and_whitespace_link(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "Ann@Example.com", "ann")
    join(client, event, "Annie", email="  ANN@example.COM ")
    assert part(db_session, "Annie").user_id == u.id


def test_unknown_email_stays_guest(client, db_session):
    _, _, event = setup(db_session)
    join(client, event, "Annie", email="nobody@example.com")
    assert part(db_session, "Annie").user_id is None


def test_inactive_user_not_linked(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    u.is_active = False
    db_session.commit()
    join(client, event, "Annie", email="ann@example.com")
    assert part(db_session, "Annie").user_id is None


def test_user_already_in_event_skips_silently(client, db_session):
    member = create_user(db_session, "mem@example.com", "mem")
    _, _, event = setup(db_session, members=[member])
    r = join(client, event, "Guesty", email="mem@example.com")
    assert r.status_code == 200
    assert part(db_session, "Guesty").user_id is None


def test_two_guests_same_email_first_wins(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "fam@example.com", "fam")
    assert join(client, event, "First", email="fam@example.com").status_code == 200
    assert join(client, event, "Second", email="fam@example.com").status_code == 200
    assert part(db_session, "First").user_id == u.id
    assert part(db_session, "Second").user_id is None


def test_guest_patch_email_links(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    token = join(client, event, "Annie").json()["token"]
    assert part(db_session, "Annie").user_id is None
    assert client.patch(f"/api/santa/me/{token}", json={"email": "ann@example.com"}).status_code == 200
    assert part(db_session, "Annie").user_id == u.id


def test_organiser_add_and_patch_link(client, db_session):
    owner, group, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    v = create_user(db_session, "bob@example.com", "bob")
    base = f"/api/groups/{group.id}/secret-santa/{event.id}/participants"
    r = client.post(base, json={"display_name": "Annie", "email": "ann@example.com"}, headers=auth_headers(owner))
    assert r.status_code == 200
    assert part(db_session, "Annie").user_id == u.id
    assert part(db_session, "Annie").source == "organiser"
    r = client.post(base, json={"display_name": "Bobby"}, headers=auth_headers(owner))
    pid = r.json()["id"]
    r = client.patch(f"{base}/{pid}", json={"email": "bob@example.com"}, headers=auth_headers(owner))
    assert r.status_code == 200
    assert part(db_session, "Bobby").user_id == v.id


def test_removed_participant_not_linked(client, db_session):
    _, _, event = setup(db_session)
    create_user(db_session, "ann@example.com", "ann")
    join(client, event, "Annie")
    p = part(db_session, "Annie")
    p.email = "ann@example.com"
    p.status = "removed"
    db_session.commit()
    assert santa.link_account_by_email(db_session, p) is False
    assert part(db_session, "Annie").user_id is None


def test_opted_out_can_link(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    join(client, event, "Annie")
    p = part(db_session, "Annie")
    p.email = "ann@example.com"
    p.status = "opted_out"
    db_session.commit()
    assert santa.link_account_by_email(db_session, p) is True
    assert part(db_session, "Annie").user_id == u.id


def test_already_linked_participant_untouched(client, db_session):
    _, _, event = setup(db_session)
    a = create_user(db_session, "a@example.com", "a")
    create_user(db_session, "b@example.com", "b")
    join(client, event, "Annie", email="a@example.com")
    p = part(db_session, "Annie")
    p.email = "b@example.com"
    db_session.commit()
    assert santa.link_account_by_email(db_session, p) is False
    assert part(db_session, "Annie").user_id == a.id


def test_link_errors_do_not_fail_join(client, db_session, monkeypatch):
    _, _, event = setup(db_session)
    create_user(db_session, "ann@example.com", "ann")

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(santa, "_find_user_by_email", boom)
    assert join(client, event, "Annie", email="ann@example.com").status_code == 200
    assert part(db_session, "Annie").user_id is None


def _conn(db):
    db.commit()
    return db.connection()


def test_retro_links_guest_and_organiser(client, db_session):
    owner, group, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    v = create_user(db_session, "bob@example.com", "bob")
    join(client, event, "Annie", email="ann@example.com")
    santa.join_as_guest(db_session, event, "Bobby", "BOB@example.com", None, None, source="organiser")
    for name in ("Annie", "Bobby"):
        db_session.query(SecretSantaParticipant).filter_by(display_name=name).update({"user_id": None})
    db_session.commit()
    assert link_participants_by_email(_conn(db_session)) == 2
    db_session.commit()
    assert part(db_session, "Annie").user_id == u.id
    assert part(db_session, "Bobby").user_id == v.id
    assert link_participants_by_email(_conn(db_session)) == 0


def test_retro_skips_unsafe_cases(client, db_session):
    member = create_user(db_session, "mem@example.com", "mem")
    _, _, event = setup(db_session, members=[member])
    fam = create_user(db_session, "fam@example.com", "fam")
    off = create_user(db_session, "off@example.com", "off")
    off.is_active = False
    db_session.commit()
    for name, mail in (
        ("Dup", "mem@example.com"),
        ("First", "fam@example.com"),
        ("Second", "fam@example.com"),
        ("Off", "off@example.com"),
        ("None", "nobody@example.com"),
        ("Gone", "fam@example.com"),
    ):
        join(client, event, name, email=mail)
    for name in ("First", "Second"):
        db_session.query(SecretSantaParticipant).filter_by(display_name=name).update({"user_id": None})
    db_session.query(SecretSantaParticipant).filter_by(display_name="Gone").update(
        {"user_id": None, "status": "removed"}
    )
    db_session.commit()
    assert link_participants_by_email(_conn(db_session)) == 1
    db_session.commit()
    assert part(db_session, "First").user_id == fam.id
    for name in ("Second", "Dup", "Off", "None", "Gone"):
        assert part(db_session, name).user_id is None


def test_wishlist_patch_needs_matching_bearer(client, db_session):
    owner, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    other = create_user(db_session, "oth@example.com", "oth")
    token = join(client, event, "Annie", email="ann@example.com").json()["token"]
    wl = create_wishlist(db_session, u.id, "Mine")
    url = f"/api/santa/me/{token}"
    r = client.patch(url, json={"wishlist_id": wl.id})
    assert r.status_code == 403
    assert r.json()["detail"] == "Sign in with the GiftGoblin account this page is linked to, to share a wishlist."
    assert client.patch(url, json={"wishlist_id": wl.id}, headers=auth_headers(other)).status_code == 403
    assert client.patch(url, json={"wishlist_id": wl.id}, headers=auth_headers(u)).status_code == 200
    assert part(db_session, "Annie").wishlist_id == wl.id
    assert client.patch(url, json={"wishlist_id": None}).status_code == 200
    assert part(db_session, "Annie").wishlist_id is None


def test_overview_has_account(client, db_session):
    owner, group, event = setup(db_session)
    create_user(db_session, "ann@example.com", "ann")
    join(client, event, "Annie", email="ann@example.com")
    join(client, event, "Zed")
    r = client.get(f"/api/groups/{group.id}/secret-santa/{event.id}/overview", headers=auth_headers(owner))
    flags = {p["display_name"]: p["has_account"] for p in r.json()["participants"]}
    assert flags["Annie"] is True
    assert flags["Zed"] is False
    assert flags["owner"] is True


def test_get_me_hides_account_state_without_matching_bearer(client, db_session):
    _, _, event = setup(db_session)
    u = create_user(db_session, "ann@example.com", "ann")
    other = create_user(db_session, "oth@example.com", "oth")
    token = join(client, event, "Annie", email="ann@example.com").json()["token"]
    wl = create_wishlist(db_session, u.id, "Mine")
    assert client.patch(
        f"/api/santa/me/{token}", json={"wishlist_id": wl.id}, headers=auth_headers(u)
    ).status_code == 200
    url = f"/api/santa/me/{token}"
    me = client.get(url).json()["me"]
    assert me["can_share_wishlist"] is False and me["wishlist_id"] is None
    me = client.get(url, headers=auth_headers(other)).json()["me"]
    assert me["can_share_wishlist"] is False and me["wishlist_id"] is None
    me = client.get(url, headers=auth_headers(u)).json()["me"]
    assert me["can_share_wishlist"] is True and me["wishlist_id"] == wl.id


def test_linking_does_not_change_responses(client, db_session):
    _, _, event = setup(db_session)
    create_user(db_session, "ann@example.com", "ann")
    a = join(client, event, "Annie", email="ann@example.com")
    b = join(client, event, "Bobby", email="nobody@example.com")
    assert a.status_code == b.status_code == 200
    ja, jb = a.json(), b.json()
    assert set(ja) == set(jb)
    for k in ("token", "personal_path", "display_name"):
        ja.pop(k), jb.pop(k)
    assert ja == jb
    ta, tb = (
        client.post(f"/api/santa/join/{event.join_token}", json={"display_name": n, "email": e}).json()["token"]
        for n, e in (("Cara", "ann@example.com"), ("Dan", "nobody@example.com"))
    )
    ra = client.patch(f"/api/santa/me/{ta}", json={"email": "ann@example.com"})
    rb = client.patch(f"/api/santa/me/{tb}", json={"email": "nobody@example.com"})
    assert ra.status_code == rb.status_code == 200
    assert set(ra.json()) == set(rb.json())


def test_legacy_exclusions_and_assignment_hide_account_names(client, db_session):
    from app.models.group import SecretSantaExclusion
    from tests.santa_helpers import add_assignment

    member = create_user(db_session, "mem@example.com", "memuser")
    member.full_name = "Mem Full"
    owner, group, event = setup(db_session, members=[member])
    ann = create_user(db_session, "ann@example.com", "annuser")
    ann.full_name = "Ann Secret"
    db_session.commit()
    join(client, event, "Annie", email="ann@example.com")
    annie = part(db_session, "Annie")
    mem_p = db_session.query(SecretSantaParticipant).filter_by(user_id=member.id).one()
    owner_p = db_session.query(SecretSantaParticipant).filter_by(user_id=owner.id).one()
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=annie.id, participant_b_id=mem_p.id))
    add_assignment(db_session, event, owner_p, annie)
    add_assignment(db_session, event, mem_p, owner_p)
    event.status = "drawn"
    db_session.commit()
    base = f"/api/groups/{group.id}/secret-santa/{event.id}"
    ex = client.get(base, headers=auth_headers(owner)).json()["exclusions"][0]
    names = {ex["user_a"]["username"], ex["user_b"]["username"]}
    assert "Annie" in names and "annuser" not in names and "memuser" in names
    r = client.get(f"{base}/my-assignment", headers=auth_headers(owner)).json()["receiver"]
    assert r == {"id": None, "username": "Annie", "full_name": "Annie"}
    r = client.get(f"{base}/my-assignment", headers=auth_headers(member)).json()["receiver"]
    assert r["id"] == owner.id and r["username"] == "owner"
