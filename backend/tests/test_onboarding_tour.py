from .test_oauth_app import CHALLENGE, VERIFIER
import pytest

from app.core.config import settings
from app.core.security import create_oauth_state_token
from app.models.app_settings import AppSettings
from app.models.user import User
from tests.conftest import auth_headers, create_user


def test_existing_users_default_to_no_tour(client, db_session):
    user = create_user(db_session, "old@example.com", "old")
    body = client.get("/api/auth/me", headers=auth_headers(user)).json()
    assert body["tour_pending"] is False


def test_finish_skip_clears_pending_without_completion(client, db_session):
    user = create_user(db_session, "skip@example.com", "skip")
    user.tour_pending = True
    db_session.commit()
    r = client.post("/api/users/me/tour/finish", json={"completed": False}, headers=auth_headers(user))
    assert r.status_code == 200
    db_session.refresh(user)
    assert user.tour_pending is False
    assert user.tour_completed_at is None


def test_finish_complete_records_time(client, db_session):
    user = create_user(db_session, "done@example.com", "done")
    user.tour_pending = True
    db_session.commit()
    client.post("/api/users/me/tour/finish", json={"completed": True}, headers=auth_headers(user))
    db_session.refresh(user)
    assert user.tour_pending is False
    assert user.tour_completed_at is not None
    assert client.get("/api/auth/me", headers=auth_headers(user)).json()["tour_pending"] is False


def test_finish_requires_login(client):
    assert client.post("/api/users/me/tour/finish", json={"completed": True}).status_code in (401, 403)


def test_admin_can_schedule_tour_for_user(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    user = create_user(db_session, "target@example.com", "target")
    r = client.post(f"/api/admin/users/{user.id}/tour", headers=auth_headers(admin))
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=auth_headers(user)).json()["tour_pending"] is True
    listed = client.get("/api/admin/users", headers=auth_headers(admin)).json()
    assert {row["id"]: row["tour_pending"] for row in listed}[user.id] is True


def test_admin_tour_unknown_user_404(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    assert client.post("/api/admin/users/9999/tour", headers=auth_headers(admin)).status_code == 404


def test_admin_tour_requires_admin(client, db_session):
    user = create_user(db_session, "plain@example.com", "plain")
    other = create_user(db_session, "other@example.com", "other")
    assert client.post(f"/api/admin/users/{other.id}/tour", headers=auth_headers(user)).status_code == 403
    assert client.post(f"/api/admin/users/{other.id}/tour").status_code in (401, 403)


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


def test_first_login_starts_tour_but_returning_login_does_not(client, db_session, oauth_on, monkeypatch):
    class Response:
        def __init__(self, body):
            self.status_code = 200
            self._body = body

        def json(self):
            return self._body

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            return Response({"access_token": "t"})

        async def get(self, url, headers=None):
            return Response({"email": "fresh@example.com", "sub": "p1", "preferred_username": "fresh", "email_verified": True})

    monkeypatch.setattr("app.api.auth.httpx.AsyncClient", FakeClient)
    state = create_oauth_state_token(code_challenge=CHALLENGE)
    assert client.post("/api/auth/oauth/callback", data={"code": "c", "state": state, "code_verifier": VERIFIER}).status_code == 200
    user = db_session.query(User).filter_by(email="fresh@example.com").one()
    assert user.tour_pending is True

    user.tour_pending = False
    db_session.commit()
    assert client.post("/api/auth/oauth/callback", data={"code": "c", "state": create_oauth_state_token(code_challenge=CHALLENGE), "code_verifier": VERIFIER}).status_code == 200
    db_session.refresh(user)
    assert user.tour_pending is False
