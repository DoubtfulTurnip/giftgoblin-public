import asyncio

from app.core.security import (
    create_access_token,
    create_mfa_challenge_token,
    create_oauth_state_token,
    get_optional_current_user,
    verify_mfa_challenge_token,
    verify_oauth_state_token,
)

from .conftest import create_user


def test_create_and_verify_mfa_challenge_token():
    token = create_mfa_challenge_token(42)
    assert verify_mfa_challenge_token(token) == 42


def test_verify_mfa_challenge_token_rejects_non_mfa_token():
    token = create_access_token({"sub": "42"})
    assert verify_mfa_challenge_token(token) is None


def test_verify_mfa_challenge_token_rejects_garbage():
    assert verify_mfa_challenge_token("not-a-token") is None


def test_create_and_verify_oauth_state_token():
    token = create_oauth_state_token()
    assert verify_oauth_state_token(token) is True


def test_oauth_state_token_marks_app_client():
    from app.core.config import settings
    from app.core.security import jwt

    app_claims = jwt.decode(create_oauth_state_token("app"), settings.SECRET_KEY)
    web_claims = jwt.decode(create_oauth_state_token(), settings.SECRET_KEY)
    assert app_claims.get("client") == "app"
    assert "client" not in web_claims
    assert verify_oauth_state_token(create_oauth_state_token("app")) is True


def test_oauth_state_token_ignores_unknown_client():
    from app.core.config import settings
    from app.core.security import jwt

    claims = jwt.decode(create_oauth_state_token("other"), settings.SECRET_KEY)
    assert "client" not in claims


def test_verify_oauth_state_token_rejects_other_token():
    token = create_access_token({"sub": "42"})
    assert verify_oauth_state_token(token) is False


def test_verify_oauth_state_token_rejects_garbage():
    assert verify_oauth_state_token("not-a-token") is False


def test_get_optional_current_user_valid_token(db_session):
    user = create_user(db_session, "opt@example.com", "opt")
    token = create_access_token({"sub": str(user.id)})

    result = asyncio.run(
        get_optional_current_user(authorization=f"Bearer {token}", db=db_session)
    )

    assert result is not None
    assert result.id == user.id


def test_get_optional_current_user_invalid_token(db_session):
    result = asyncio.run(
        get_optional_current_user(authorization="Bearer not-a-token", db=db_session)
    )

    assert result is None


def test_get_optional_current_user_missing_header(db_session):
    result = asyncio.run(get_optional_current_user(authorization=None, db=db_session))

    assert result is None


def test_mfa_challenge_and_oauth_state_are_not_access_tokens(client, db_session):
    user = create_user(db_session, "purpose@example.com", "purpose")
    for token in (create_mfa_challenge_token(user.id), create_oauth_state_token()):
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


def test_inactive_user_cannot_authenticate_optional_routes(db_session):
    user = create_user(db_session, "inactive@example.com", "inactive")
    user.is_active = False
    db_session.commit()
    token = create_access_token({"sub": str(user.id)})
    assert asyncio.run(get_optional_current_user(authorization=f"Bearer {token}", db=db_session)) is None


def test_disabled_account_access_token_requires_sign_in(client, db_session):
    user = create_user(db_session, "disabled@example.com", "disabled")
    user.is_active = False
    db_session.commit()
    token = create_access_token({"sub": str(user.id)})
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
