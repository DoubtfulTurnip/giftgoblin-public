import smtplib

import pytest

from app.core.config import settings
from app.core.mailer import send_email_detailed
from app.core.managed_settings import SmtpConfig, get_oauth_config, get_smtp_config
from app.core.secret_store import decrypt_secret, encrypt_secret
from app.models.app_settings import AppSettings

from .conftest import auth_headers, create_user

OAUTH_ENV = (
    "OAUTH_CLIENT_ID",
    "OAUTH_CLIENT_SECRET",
    "OAUTH_AUTHORIZE_URL",
    "OAUTH_TOKEN_URL",
    "OAUTH_USERINFO_URL",
    "OAUTH_END_SESSION_URL",
    "OAUTH_REDIRECT_URI",
    "OAUTH_APP_REDIRECT_URI",
    "SMTP_HOST",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "SMTP_FROM_EMAIL",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in OAUTH_ENV:
        monkeypatch.setattr(settings, name, "")
    monkeypatch.delenv("SMTP_PORT", raising=False)


@pytest.fixture
def admin(db_session):
    return create_user(db_session, "admin@example.com", "admin", is_admin=True)


def by_key(entries):
    return {e["key"]: e for e in entries}


def test_secret_store_round_trip_and_legacy_plaintext():
    stored = encrypt_secret("hunter2")
    assert stored != "hunter2"
    assert stored.startswith("enc:v1:")
    assert decrypt_secret(stored) == "hunter2"
    assert decrypt_secret("old-plain-value") == "old-plain-value"
    assert decrypt_secret(None) is None
    assert decrypt_secret("enc:v1:not-a-real-token") is None


def test_admin_can_save_oauth_settings_and_secret_is_encrypted_and_hidden(client, db_session, admin):
    response = client.put(
        "/api/admin/settings/oauth",
        headers=auth_headers(admin),
        data={
            "oauth_client_id": "client-123",
            "oauth_client_secret": "super-secret-value",
            "oauth_authorize_url": "https://idp.example/authorize",
            "oauth_token_url": "https://idp.example/token",
            "oauth_userinfo_url": "https://idp.example/userinfo",
            "oauth_redirect_uri": "https://gifts.example/oauth/callback",
            "oauth_app_redirect_uri": "giftgoblin://oauth/callback",
        },
    )

    assert response.status_code == 200
    entries = by_key(response.json())
    assert entries["oauth_client_id"]["admin_value"] == "client-123"
    assert entries["oauth_client_id"]["locked"] is False
    secret = entries["oauth_client_secret"]
    assert secret["is_set"] is True
    assert secret["admin_value"] == ""
    assert secret["effective_value"] is None
    assert "super-secret-value" not in response.text

    db_session.expire_all()
    raw = db_session.query(AppSettings).filter(AppSettings.id == 1).one().oauth_client_secret
    assert raw.startswith("enc:v1:") and "super-secret-value" not in raw

    config = get_oauth_config(db_session)
    assert config.client_secret == "super-secret-value"
    assert config.enabled is True
    assert config.app_redirect_uri == "giftgoblin://oauth/callback"


def test_environment_value_wins_locks_the_field_and_is_not_overwritten(client, db_session, admin, monkeypatch):
    monkeypatch.setattr(settings, "OAUTH_CLIENT_ID", "from-env")

    listed = by_key(client.get("/api/admin/settings/oauth", headers=auth_headers(admin)).json())
    assert listed["oauth_client_id"]["locked"] is True
    assert listed["oauth_client_id"]["env_value"] == "from-env"
    assert listed["oauth_client_id"]["env_var"] == "OAUTH_CLIENT_ID"
    assert listed["oauth_token_url"]["locked"] is False

    response = client.put(
        "/api/admin/settings/oauth",
        headers=auth_headers(admin),
        data={"oauth_client_id": "from-admin", "oauth_token_url": "https://idp.example/token"},
    )

    assert response.status_code == 200
    assert get_oauth_config(db_session).client_id == "from-env"
    db_session.expire_all()
    row = db_session.query(AppSettings).filter(AppSettings.id == 1).one()
    assert row.oauth_client_id is None
    assert row.oauth_token_url == "https://idp.example/token"


def test_blank_secret_keeps_stored_value_and_clear_removes_it(client, db_session, admin):
    headers = auth_headers(admin)
    client.put("/api/admin/settings/email", headers=headers, data={"smtp_password": "first-pass"})

    client.put("/api/admin/settings/email", headers=headers, data={"smtp_password": ""})
    assert get_smtp_config(db_session).password == "first-pass"

    client.put("/api/admin/settings/email", headers=headers, data={"smtp_password__clear": "1"})
    assert get_smtp_config(db_session).password == ""


@pytest.mark.parametrize(
    "path,field,value",
    [
        ("oauth", "oauth_token_url", "not-a-url"),
        ("oauth", "oauth_app_redirect_uri", "no-scheme"),
        ("email", "smtp_port", "99999"),
        ("email", "smtp_port", "abc"),
        ("email", "smtp_from_email", "not-an-email"),
    ],
)
def test_invalid_values_are_rejected(client, admin, path, field, value):
    response = client.put(f"/api/admin/settings/{path}", headers=auth_headers(admin), data={field: value})
    assert response.status_code == 400


def test_non_admins_cannot_read_or_change_these_settings(client, db_session):
    user = create_user(db_session, "user@example.com", "user")
    for path in ("oauth", "email"):
        assert client.get(f"/api/admin/settings/{path}", headers=auth_headers(user)).status_code in (401, 403)
        assert client.put(f"/api/admin/settings/{path}", headers=auth_headers(user), data={}).status_code in (401, 403)


def test_saving_oauth_in_admin_marks_sign_in_as_configured(client, admin):
    assert client.get("/api/auth/config").json()["oauth_configured"] is False

    client.put(
        "/api/admin/settings/oauth",
        headers=auth_headers(admin),
        data={"oauth_client_id": "id", "oauth_client_secret": "secret"},
    )

    assert client.get("/api/auth/config").json()["oauth_configured"] is True


def test_email_port_defaults_and_env_port_locks(client, db_session, admin, monkeypatch):
    assert get_smtp_config(db_session).port == 587
    listed = by_key(client.get("/api/admin/settings/email", headers=auth_headers(admin)).json())
    assert listed["smtp_port"]["locked"] is False

    client.put("/api/admin/settings/email", headers=auth_headers(admin), data={"smtp_port": "2525"})
    assert get_smtp_config(db_session).port == 2525

    monkeypatch.setenv("SMTP_PORT", "465")
    assert get_smtp_config(db_session).port == 465
    listed = by_key(client.get("/api/admin/settings/email", headers=auth_headers(admin)).json())
    assert listed["smtp_port"]["locked"] is True


def test_test_email_reports_when_email_is_not_configured(client, admin):
    response = client.post("/api/admin/settings/email/test", headers=auth_headers(admin))
    assert response.status_code == 200
    assert response.json()["ok"] is False


def test_test_email_sends_to_the_signed_in_admin(client, admin, monkeypatch):
    client.put(
        "/api/admin/settings/email",
        headers=auth_headers(admin),
        data={"smtp_host": "smtp.example", "smtp_user": "me@example.com", "smtp_password": "pw"},
    )
    sent = {}

    def fake_send(to_email, subject, text_body, html_body=None, config=None):
        sent.update(to=to_email, host=config.host, password=config.password)
        return True, "Sent"

    monkeypatch.setattr("app.api.admin.send_email_detailed", fake_send)
    response = client.post("/api/admin/settings/email/test", headers=auth_headers(admin))

    assert response.json()["ok"] is True
    assert sent == {"to": "admin@example.com", "host": "smtp.example", "password": "pw"}


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port
        self.calls = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        self.calls.append("ehlo")

    def has_extn(self, name):
        return True

    def starttls(self):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def sendmail(self, sender, to, message):
        self.calls.append(("sendmail", sender, to))


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_mailer_sends_with_starttls_on_port_587(fake_smtp):
    config = SmtpConfig("smtp.example", 587, "me@example.com", "pw", "")
    ok, detail = send_email_detailed("to@example.com", "Hi", "Body", config=config)

    assert ok is True, detail
    calls = fake_smtp.instances[0].calls
    assert "starttls" in calls
    assert ("login", "me@example.com", "pw") in calls
    assert ("sendmail", "me@example.com", "to@example.com") in calls


def test_mailer_uses_implicit_tls_on_port_465(fake_smtp):
    config = SmtpConfig("smtp.example", 465, "me@example.com", "pw", "from@example.com")
    ok, _ = send_email_detailed("to@example.com", "Hi", "Body", config=config)

    assert ok is True
    calls = fake_smtp.instances[0].calls
    assert "starttls" not in calls
    assert ("sendmail", "from@example.com", "to@example.com") in calls


def test_mailer_reports_a_failure_instead_of_raising(monkeypatch):
    class Boom:
        def __init__(self, *args, **kwargs):
            raise OSError("connection refused")

    monkeypatch.setattr(smtplib, "SMTP", Boom)
    config = SmtpConfig("smtp.example", 587, "me@example.com", "pw", "")
    ok, detail = send_email_detailed("to@example.com", "Hi", "Body", config=config)

    assert ok is False
    assert "connection refused" in detail


def test_mailer_sends_without_login_when_the_server_needs_none(fake_smtp):
    config = SmtpConfig("relay.local", 25, "", "", "gifts@example.com")
    ok, detail = send_email_detailed("to@example.com", "Hi", "Body", config=config)

    assert ok is True, detail
    calls = fake_smtp.instances[0].calls
    assert not any(isinstance(c, tuple) and c[0] == "login" for c in calls)
    assert ("sendmail", "gifts@example.com", "to@example.com") in calls


def test_mailer_explains_when_there_is_no_sender_address(fake_smtp):
    config = SmtpConfig("relay.local", 25, "", "", "")
    ok, detail = send_email_detailed("to@example.com", "Hi", "Body", config=config)

    assert ok is False
    assert "From address" in detail
    assert fake_smtp.instances == []


def test_mailer_skips_when_email_is_not_configured():
    ok, detail = send_email_detailed("to@example.com", "Hi", "Body", config=SmtpConfig("", 587, "", "", ""))
    assert ok is False
    assert "not configured" in detail
