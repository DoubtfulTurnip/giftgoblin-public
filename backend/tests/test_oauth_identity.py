from urllib.parse import parse_qs, urlsplit

import pyotp

from app.core.config import settings
from app.core.security import create_mfa_challenge_token
from app.models.user import User
from .conftest import create_user
from .test_oauth_app import oauth_on, CHALLENGE, VERIFIER, _capture_token_request


def authorize(client, client_kind="web"):
    response = client.get("/api/auth/oauth/authorize", params={"client": client_kind, "code_challenge": CHALLENGE})
    assert response.status_code == 200
    return parse_qs(urlsplit(response.json()["auth_url"]).query)


def callback(client, client_kind="web", verifier=VERIFIER):
    state = authorize(client, client_kind)["state"][0]
    return client.post("/api/auth/oauth/callback", data={"code": "fixture", "state": state, "code_verifier": verifier})


def mock_provider(monkeypatch, profile):
    class Response:
        status_code = 200
        def __init__(self, body):
            self.body = body
        def json(self):
            return self.body

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *exc):
            pass
        async def post(self, url, data=None):
            return Response({"access_token": "fixture-only"})
        async def get(self, url, headers=None):
            return Response(profile)

    monkeypatch.setattr("app.api.auth.httpx.AsyncClient", FakeClient)


def test_web_authorize_requires_pkce(client, oauth_on):
    assert client.get("/api/auth/oauth/authorize").status_code == 400
    query = authorize(client)
    assert query["code_challenge"] == [CHALLENGE]
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"] != authorize(client)["state"]


def test_web_and_native_callback_reject_other_session_verifier_before_exchange(client, oauth_on, monkeypatch):
    sent = _capture_token_request(monkeypatch)
    for kind in ("web", "app"):
        assert callback(client, kind, "A" * 43).status_code == 400
        assert not sent


def test_new_unverified_email_is_not_registered(client, db_session, oauth_on, monkeypatch):
    mock_provider(monkeypatch, {"email": "unverified@example.com", "email_verified": False, "sub": "unverified-id"})
    assert callback(client).status_code == 403
    assert db_session.query(User).count() == 0


def test_linked_account_subject_cannot_be_replaced_by_equal_email(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "linked@example.com", "linked")
    user.oauth_provider, user.oauth_subject = "SSO", "original-subject"
    db_session.commit()
    mock_provider(monkeypatch, {"email": user.email, "email_verified": True, "sub": "other-subject"})
    assert callback(client).status_code == 403
    db_session.refresh(user)
    assert user.oauth_subject == "original-subject"


def test_linked_subject_survives_email_change_without_relinking(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "linked@example.com", "linked")
    user.oauth_provider, user.oauth_subject = "SSO", "stable-subject"
    db_session.commit()
    mock_provider(monkeypatch, {"email": "changed@example.com", "email_verified": True, "sub": "stable-subject"})
    response = callback(client)
    assert response.status_code == 200
    assert response.json()["user"]["id"] == user.id
    db_session.refresh(user)
    assert user.email == "linked@example.com"
    assert db_session.query(User).count() == 1


def test_disabled_linked_subject_cannot_receive_access_token(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "disabled@example.com", "disabled")
    user.oauth_provider, user.oauth_subject = "SSO", "disabled-subject"
    user.is_active = False
    db_session.commit()
    mock_provider(monkeypatch, {"email": user.email, "email_verified": True, "sub": "disabled-subject"})
    assert callback(client).status_code == 403


def test_disabled_mfa_user_cannot_receive_access_token(client, db_session):
    user = create_user(db_session, "disabled-mfa@example.com", "disabled-mfa")
    user.mfa_enabled = True
    user.mfa_secret = pyotp.random_base32()
    user.is_active = False
    db_session.commit()
    response = client.post("/api/auth/verify-mfa", data={
        "mfa_challenge_token": create_mfa_challenge_token(user.id),
        "token": pyotp.TOTP(user.mfa_secret).now(),
    })
    assert response.status_code == 403


def test_existing_unbound_local_account_requires_explicit_verified_link_policy(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "local@example.com", "local")
    mock_provider(monkeypatch, {"email": user.email, "email_verified": True, "sub": "local-linked"})
    assert callback(client).status_code == 403
    db_session.refresh(user)
    assert user.oauth_subject is None


def test_explicit_transition_requires_verified_email_and_never_replaces_subject(client, db_session, oauth_on, monkeypatch):
    monkeypatch.setattr(settings, "OAUTH_ALLOW_VERIFIED_EMAIL_LINKING", True)
    user = create_user(db_session, "migration@example.com", "migration")
    mock_provider(monkeypatch, {"email": user.email, "email_verified": False, "sub": "stable-migration"})
    assert callback(client).status_code == 403
    mock_provider(monkeypatch, {"email": user.email, "email_verified": True, "sub": "stable-migration"})
    response = callback(client)
    assert response.status_code == 200
    assert response.json()["user"]["id"] == user.id
    db_session.refresh(user)
    assert user.oauth_subject == "stable-migration"
    mock_provider(monkeypatch, {"email": user.email, "email_verified": True, "sub": "replacement"})
    assert callback(client).status_code == 403


def test_legacy_linked_identity_does_not_rely_on_email_claim(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "legacy@example.com", "legacy")
    user.oauth_provider, user.oauth_subject = "SSO", "stable-linked"
    db_session.commit()
    mock_provider(monkeypatch, {"email": user.email, "sub": "stable-linked"})
    assert callback(client).json()["user"]["id"] == user.id


def test_provider_name_mismatch_requires_explicit_migration(client, db_session, oauth_on, monkeypatch):
    user = create_user(db_session, "other-provider@example.com", "other-provider")
    user.oauth_provider, user.oauth_subject = "Old provider", "stable-subject"
    db_session.commit()
    mock_provider(monkeypatch, {"email": "changed@example.com", "email_verified": True, "sub": "stable-subject"})
    assert callback(client).status_code == 403
    assert db_session.query(User).count() == 1
