from .test_oauth_app import CHALLENGE, VERIFIER
import pytest

from app.bootstrap import seed_achievements_if_needed
from app.core.config import settings
from app.core.security import create_oauth_state_token
from app.models.achievement import Achievement, UserAchievement
from app.models.app_settings import AppSettings
from app.models.group import SecretSantaParticipant
from app.models.wishlist import Item
from app.services.achievement_service import check_guest_to_member_achievement
from tests.conftest import create_user, create_wishlist
from tests.santa_helpers import make_event, make_group

NAME = "Guest of Honour"


@pytest.fixture(autouse=True)
def seeded(db_session):
    seed_achievements_if_needed(db_session)


def earned(db, user):
    db.expire_all()
    return (
        db.query(UserAchievement)
        .join(Achievement, Achievement.id == UserAchievement.achievement_id)
        .filter(UserAchievement.user_id == user.id, Achievement.name == NAME, UserAchievement.is_completed.is_(True))
        .count()
        == 1
    )


def add_guest(db, event, email, source="guest", status="in", name="Gus"):
    participant = SecretSantaParticipant(
        event_id=event.id, source=source, display_name=name, name_key=name.lower(),
        status=status, email=email,
    )
    db.add(participant)
    db.commit()
    return participant


def santa_event(db):
    owner = create_user(db, "owner@example.com", "owner")
    return make_event(db, make_group(db, owner), owner)


def test_achievement_is_seeded(db_session):
    ach = db_session.query(Achievement).filter_by(name=NAME).one()
    assert not ach.is_hidden


def test_awarded_for_matching_santa_guest_email(db_session):
    event = santa_event(db_session)
    add_guest(db_session, event, "Gus@Example.com ")
    user = create_user(db_session, "gus@example.com", "gus")
    result = check_guest_to_member_achievement(db_session, user)
    assert [row["name"] for row in result] == [NAME]
    assert earned(db_session, user)


def test_awarded_for_recorded_purchase_email(db_session):
    owner = create_user(db_session, "list@example.com", "listowner")
    wishlist = create_wishlist(db_session, owner.id)
    db_session.add(Item(title="Mug", wishlist_id=wishlist.id, owner_id=owner.id, bought_by_email="friend@example.com"))
    db_session.commit()
    user = create_user(db_session, "friend@example.com", "friend")
    assert check_guest_to_member_achievement(db_session, user)
    assert earned(db_session, user)


def test_not_awarded_without_match(db_session):
    event = santa_event(db_session)
    add_guest(db_session, event, "someone@example.com")
    user = create_user(db_session, "other@example.com", "other")
    assert check_guest_to_member_achievement(db_session, user) == []
    assert not earned(db_session, user)


def test_member_participants_and_removed_guests_do_not_count(db_session):
    event = santa_event(db_session)
    add_guest(db_session, event, "member@example.com", source="member", name="Mem")
    add_guest(db_session, event, "gone@example.com", status="removed", name="Gone")
    first = create_user(db_session, "member@example.com", "member")
    second = create_user(db_session, "gone@example.com", "gone")
    assert check_guest_to_member_achievement(db_session, first) == []
    assert check_guest_to_member_achievement(db_session, second) == []


def test_awarded_only_once(db_session):
    event = santa_event(db_session)
    add_guest(db_session, event, "gus@example.com")
    user = create_user(db_session, "gus@example.com", "gus")
    assert check_guest_to_member_achievement(db_session, user)
    assert check_guest_to_member_achievement(db_session, user) == []


def test_user_without_email_is_ignored(db_session):
    user = create_user(db_session, "x@example.com", "x")
    user.email = ""
    assert check_guest_to_member_achievement(db_session, user) == []


@pytest.fixture
def oauth_on(db_session):
    originals = (settings.OAUTH_CLIENT_ID, settings.OAUTH_CLIENT_SECRET, settings.OAUTH_AUTHORIZE_URL,
                 settings.OAUTH_TOKEN_URL, settings.OAUTH_USERINFO_URL, settings.OAUTH_REDIRECT_URI)
    settings.OAUTH_REDIRECT_URI = "https://gg.example/oauth/callback"
    settings.OAUTH_CLIENT_ID = "client"
    settings.OAUTH_CLIENT_SECRET = "secret"
    settings.OAUTH_AUTHORIZE_URL = "https://idp.example/authorize"
    settings.OAUTH_TOKEN_URL = "https://idp.example/token"
    settings.OAUTH_USERINFO_URL = "https://idp.example/userinfo"
    db_session.add(AppSettings(id=1, oauth_login_enabled=True, oauth_provider_name="Plex"))
    db_session.commit()
    yield
    (settings.OAUTH_CLIENT_ID, settings.OAUTH_CLIENT_SECRET, settings.OAUTH_AUTHORIZE_URL,
     settings.OAUTH_TOKEN_URL, settings.OAUTH_USERINFO_URL, settings.OAUTH_REDIRECT_URI) = originals


def test_first_plex_login_awards_it(client, db_session, oauth_on, monkeypatch):
    event = santa_event(db_session)
    add_guest(db_session, event, "newbie@example.com")

    class Response:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            return Response(200, {"access_token": "t"})

        async def get(self, url, headers=None):
            return Response(200, {"email": "newbie@example.com", "sub": "plex-1", "preferred_username": "newbie", "email_verified": True})

    monkeypatch.setattr("app.api.auth.httpx.AsyncClient", FakeClient)
    r = client.post("/api/auth/oauth/callback", data={"code": "c", "state": create_oauth_state_token(code_challenge=CHALLENGE), "code_verifier": VERIFIER})
    assert r.status_code == 200
    from app.models.user import User
    user = db_session.query(User).filter_by(email="newbie@example.com").one()
    assert earned(db_session, user)


def test_signed_in_self_purchase_does_not_count(db_session):
    owner = create_user(db_session, "list2@example.com", "listowner2")
    member = create_user(db_session, "buyer@example.com", "buyer")
    wishlist = create_wishlist(db_session, owner.id)
    db_session.add(Item(title="Lamp", wishlist_id=wishlist.id, owner_id=owner.id,
                        bought_by_email="buyer@example.com", bought_by_user_id=member.id))
    db_session.commit()
    assert check_guest_to_member_achievement(db_session, member) == []
