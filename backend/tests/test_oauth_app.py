import pytest

from app.core.config import settings
from app.core.security import create_oauth_state_token
from app.models.app_settings import AppSettings

CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"


@pytest.fixture
def oauth_on(db_session):
    originals = (
        settings.OAUTH_CLIENT_ID,
        settings.OAUTH_CLIENT_SECRET,
        settings.OAUTH_AUTHORIZE_URL,
        settings.OAUTH_TOKEN_URL,
        settings.OAUTH_REDIRECT_URI,
        settings.OAUTH_APP_REDIRECT_URI,
    )
    settings.OAUTH_REDIRECT_URI = "https://gg.example/oauth/callback"
    settings.OAUTH_APP_REDIRECT_URI = ""
    settings.OAUTH_CLIENT_ID = "client"
    settings.OAUTH_CLIENT_SECRET = "secret"
    settings.OAUTH_AUTHORIZE_URL = "https://idp.example/authorize"
    settings.OAUTH_TOKEN_URL = "https://idp.example/token"
    db_session.add(AppSettings(id=1, oauth_login_enabled=True, oauth_provider_name="SSO"))
    db_session.commit()
    yield
    (
        settings.OAUTH_CLIENT_ID,
        settings.OAUTH_CLIENT_SECRET,
        settings.OAUTH_AUTHORIZE_URL,
        settings.OAUTH_TOKEN_URL,
        settings.OAUTH_REDIRECT_URI,
        settings.OAUTH_APP_REDIRECT_URI,
    ) = originals


def test_web_authorize_adds_pkce(client, oauth_on):
    url = client.get("/api/auth/oauth/authorize", params={"client": "web", "code_challenge": CHALLENGE}).json()["auth_url"]
    assert f"code_challenge={CHALLENGE}&code_challenge_method=S256" in url


def test_app_authorize_requires_challenge(client, oauth_on):
    assert client.get("/api/auth/oauth/authorize", params={"client": "app"}).status_code == 400
    assert client.get("/api/auth/oauth/authorize", params={"client": "app", "code_challenge": "short"}).status_code == 400


def test_app_authorize_adds_s256_challenge(client, oauth_on):
    url = client.get(
        "/api/auth/oauth/authorize", params={"client": "app", "code_challenge": CHALLENGE}
    ).json()["auth_url"]
    assert f"code_challenge={CHALLENGE}&code_challenge_method=S256" in url


def test_callback_rejects_malformed_verifier(client, oauth_on):
    response = client.post(
        "/api/auth/oauth/callback",
        data={"code": "c", "state": create_oauth_state_token("app", CHALLENGE), "code_verifier": "bad"},
    )
    assert response.status_code == 400


def test_callback_sends_verifier_to_provider(client, oauth_on, monkeypatch):
    sent = {}

    class FakeResponse:
        status_code = 400

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            sent.update(data)
            return FakeResponse()

    monkeypatch.setattr("app.api.auth.httpx.AsyncClient", FakeClient)
    client.post(
        "/api/auth/oauth/callback",
        data={"code": "c", "state": create_oauth_state_token("app", CHALLENGE), "code_verifier": VERIFIER},
    )
    assert sent["code_verifier"] == VERIFIER

    sent.clear()
    client.post("/api/auth/oauth/callback", data={"code": "c", "state": create_oauth_state_token(code_challenge=CHALLENGE), "code_verifier": VERIFIER})
    assert sent["code_verifier"] == VERIFIER


class _FakeResponse:
    status_code = 400


def _capture_token_request(monkeypatch):
    sent = {}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            sent.update(data)
            return _FakeResponse()

    monkeypatch.setattr("app.api.auth.httpx.AsyncClient", FakeClient)
    return sent


def test_app_authorize_uses_app_redirect_uri_when_set(client, oauth_on):
    settings.OAUTH_APP_REDIRECT_URI = "giftgoblin://oauth/callback"
    app_url = client.get(
        "/api/auth/oauth/authorize", params={"client": "app", "code_challenge": CHALLENGE}
    ).json()["auth_url"]
    web_url = client.get("/api/auth/oauth/authorize", params={"client": "web", "code_challenge": CHALLENGE}).json()["auth_url"]
    assert "redirect_uri=giftgoblin%3A%2F%2Foauth%2Fcallback&" in app_url
    assert "redirect_uri=https://gg.example/oauth/callback&" in web_url


def test_app_authorize_falls_back_to_web_redirect_uri(client, oauth_on):
    url = client.get(
        "/api/auth/oauth/authorize", params={"client": "app", "code_challenge": CHALLENGE}
    ).json()["auth_url"]
    assert "redirect_uri=https://gg.example/oauth/callback&" in url


def test_callback_exchange_uses_matching_redirect_uri(client, oauth_on, monkeypatch):
    settings.OAUTH_APP_REDIRECT_URI = "giftgoblin://oauth/callback"
    sent = _capture_token_request(monkeypatch)

    client.post(
        "/api/auth/oauth/callback",
        data={"code": "c", "state": create_oauth_state_token("app", CHALLENGE), "code_verifier": VERIFIER},
    )
    assert sent["redirect_uri"] == "giftgoblin://oauth/callback"

    sent.clear()
    client.post("/api/auth/oauth/callback", data={"code": "c", "state": create_oauth_state_token(code_challenge=CHALLENGE), "code_verifier": VERIFIER})
    assert sent["redirect_uri"] == "https://gg.example/oauth/callback"
