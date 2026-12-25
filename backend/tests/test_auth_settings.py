from app.core.config import settings
from app.models.app_settings import AppSettings

from .conftest import auth_headers, create_user


def test_public_auth_config_defaults_to_local_login(client):
    response = client.get("/api/auth/config")

    assert response.status_code == 200
    payload = response.json()
    assert payload["local_login_enabled"] is True
    assert payload["oauth_login_enabled"] is False
    assert payload["oauth_provider_name"] == "SSO"


def test_setup_initialize_sets_local_only_defaults(client, monkeypatch, db_session):
    monkeypatch.setattr("app.api.auth.get_password_hash", lambda password: f"hashed::{password}")
    response = client.post(
        "/api/auth/setup/initialize",
        data={
            "email": "admin@example.com",
            "username": "admin",
            "password": "supersecret123",
            "full_name": "Admin User",
        },
    )

    assert response.status_code == 200

    app_settings = db_session.query(AppSettings).filter(AppSettings.id == 1).first()
    assert app_settings is not None
    assert app_settings.local_login_enabled is True
    assert app_settings.oauth_login_enabled is False
    assert app_settings.oauth_provider_name == "SSO"
    assert app_settings.allow_public_registration is False


def test_local_login_and_registration_can_be_disabled(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    app_settings = AppSettings(
        id=1,
        local_login_enabled=False,
        oauth_login_enabled=True,
        oauth_provider_name="Plex",
        allow_public_registration=False,
    )
    db_session.add(app_settings)
    db_session.commit()

    login_response = client.post("/api/auth/login", data={"username": "admin@example.com", "password": "password123"})
    register_response = client.post(
        "/api/auth/register",
        data={"email": "user@example.com", "username": "user", "password": "password123"},
    )
    settings_response = client.get("/api/admin/settings/auth", headers=auth_headers(admin))

    assert login_response.status_code == 403
    assert register_response.status_code == 403
    assert settings_response.status_code == 200
    assert settings_response.json()["oauth_provider_name"] == "Plex"


def test_admin_can_update_auth_settings(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)

    response = client.put(
        "/api/admin/settings/auth",
        headers=auth_headers(admin),
        data={
            "local_login_enabled": "false",
            "oauth_login_enabled": "true",
            "oauth_provider_name": "Plex",
            "allow_public_registration": "false",
        },
    )
    assert response.status_code == 400

    original_client_id = settings.OAUTH_CLIENT_ID
    original_client_secret = settings.OAUTH_CLIENT_SECRET
    settings.OAUTH_CLIENT_ID = "authentik-client"
    settings.OAUTH_CLIENT_SECRET = "authentik-secret"

    try:
        response = client.put(
            "/api/admin/settings/auth",
            headers=auth_headers(admin),
            data={
                "local_login_enabled": "false",
                "oauth_login_enabled": "true",
                "oauth_provider_name": "Plex",
                "allow_public_registration": "false",
            },
        )
    finally:
        settings.OAUTH_CLIENT_ID = original_client_id
        settings.OAUTH_CLIENT_SECRET = original_client_secret

    assert response.status_code == 200
    payload = response.json()
    assert payload["local_login_enabled"] is False
    assert payload["oauth_login_enabled"] is True
    assert payload["oauth_provider_name"] == "Plex"


def test_setup_rejects_passwords_longer_than_bcrypt_limit(client):
    response = client.post(
        "/api/auth/setup/initialize",
        data={
            "email": "admin@example.com",
            "username": "admin",
            "password": "a" * 73,
            "full_name": "Admin User",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Password must be 72 bytes or fewer"
