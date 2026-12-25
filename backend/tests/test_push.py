import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import push
from app.core.config import settings
from app.core.managed_settings import get_push_config
from app.core.secret_store import encrypt_secret
from app.models.app_settings import AppSettings
from app.models.device_token import DeviceToken
from app.models.notification import Notification

from .conftest import auth_headers, create_user

TOKEN_A = "a" * 40
TOKEN_B = "b" * 40


def fake_service_account(project_id: str = "demo-project") -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return json.dumps({
        "type": "service_account",
        "project_id": project_id,
        "private_key": pem,
        "client_email": f"firebase-adminsdk@{project_id}.iam.gserviceaccount.com",
    })


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.setattr(settings, "FCM_SERVICE_ACCOUNT_JSON", "")


@pytest.fixture
def admin(db_session):
    return create_user(db_session, "admin@example.com", "admin", is_admin=True)


@pytest.fixture
def member(db_session):
    return create_user(db_session, "member@example.com", "member")


def configure_push(db_session):
    row = db_session.query(AppSettings).filter(AppSettings.id == 1).first()
    if row is None:
        row = AppSettings(id=1)
        db_session.add(row)
    row.fcm_service_account = encrypt_secret(fake_service_account())
    db_session.commit()


def use_session(monkeypatch, session):
    monkeypatch.setattr(push, "_client", lambda _json: (session, "demo-project"))


def test_admin_saves_service_account_encrypted_and_hidden(client, db_session, admin):
    account = fake_service_account()
    response = client.put(
        "/api/admin/settings/push",
        headers=auth_headers(admin),
        data={"fcm_service_account": account},
    )

    assert response.status_code == 200
    entry = response.json()[0]
    assert entry["is_set"] is True
    assert entry["admin_value"] == ""
    assert "private_key" not in response.text

    db_session.expire_all()
    raw = db_session.query(AppSettings).filter(AppSettings.id == 1).one().fcm_service_account
    assert raw.startswith("enc:v1:") and "private_key" not in raw
    assert get_push_config(db_session).enabled is True


@pytest.mark.parametrize("value", ["not json", json.dumps({"type": "authorized_user"}), json.dumps([1, 2])])
def test_invalid_service_account_is_rejected(client, admin, value):
    response = client.put(
        "/api/admin/settings/push",
        headers=auth_headers(admin),
        data={"fcm_service_account": value},
    )

    assert response.status_code == 400


def test_environment_value_locks_the_push_setting(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "FCM_SERVICE_ACCOUNT_JSON", fake_service_account())

    entry = client.get("/api/admin/settings/push", headers=auth_headers(admin)).json()[0]

    assert entry["locked"] is True
    assert entry["env_var"] == "FCM_SERVICE_ACCOUNT_JSON"
    assert entry["env_value"] is None


def test_push_settings_are_admin_only(client, member):
    assert client.get("/api/admin/settings/push", headers=auth_headers(member)).status_code in (401, 403)


def test_device_registration_moves_a_token_to_the_latest_user(client, db_session, admin, member):
    body = {"token": TOKEN_A, "platform": "android"}
    assert client.post("/api/notifications/devices", headers=auth_headers(admin), json=body).status_code == 200
    assert client.post("/api/notifications/devices", headers=auth_headers(member), json=body).status_code == 200

    devices = db_session.query(DeviceToken).all()
    assert len(devices) == 1
    assert devices[0].user_id == member.id


def test_a_user_can_only_remove_their_own_device(client, db_session, admin, member):
    body = {"token": TOKEN_A}
    client.post("/api/notifications/devices", headers=auth_headers(admin), json=body)

    client.request("DELETE", "/api/notifications/devices", headers=auth_headers(member), json=body)
    assert db_session.query(DeviceToken).count() == 1

    client.request("DELETE", "/api/notifications/devices", headers=auth_headers(admin), json=body)
    assert db_session.query(DeviceToken).count() == 0


def test_short_tokens_are_rejected(client, admin):
    response = client.post("/api/notifications/devices", headers=auth_headers(admin), json={"token": "short"})

    assert response.status_code == 422


def test_send_to_user_posts_to_fcm_for_each_device(db_session, member, monkeypatch):
    configure_push(db_session)
    db_session.add_all([DeviceToken(user_id=member.id, token=TOKEN_A), DeviceToken(user_id=member.id, token=TOKEN_B)])
    db_session.commit()
    session = FakeSession([FakeResponse(), FakeResponse()])
    use_session(monkeypatch, session)

    result = push.send_to_user(db_session, member.id, "Hello", "A gift was added")

    assert result.sent == 2 and result.failed == 0 and result.ok
    url, payload = session.calls[0]
    assert url == "https://fcm.googleapis.com/v1/projects/demo-project/messages:send"
    assert payload["message"]["notification"] == {"title": "Hello", "body": "A gift was added"}
    assert payload["message"]["token"] in (TOKEN_A, TOKEN_B)


def test_unregistered_tokens_are_removed(db_session, member, monkeypatch):
    configure_push(db_session)
    db_session.add_all([DeviceToken(user_id=member.id, token=TOKEN_A), DeviceToken(user_id=member.id, token=TOKEN_B)])
    db_session.commit()
    gone = FakeResponse(404, {"error": {"status": "NOT_FOUND", "message": "Requested entity was not found."}})
    use_session(monkeypatch, FakeSession([gone, FakeResponse()]))

    result = push.send_to_user(db_session, member.id, "Hello")

    assert result.removed == 1 and result.sent == 1
    assert db_session.query(DeviceToken).count() == 1


def test_other_fcm_errors_keep_the_token_and_report_the_message(db_session, member, monkeypatch):
    configure_push(db_session)
    db_session.add(DeviceToken(user_id=member.id, token=TOKEN_A))
    db_session.commit()
    denied = FakeResponse(403, {"error": {"status": "PERMISSION_DENIED", "message": "API not enabled"}})
    use_session(monkeypatch, FakeSession([denied]))

    result = push.send_to_user(db_session, member.id, "Hello")

    assert result.failed == 1 and result.detail == "API not enabled" and not result.ok
    assert db_session.query(DeviceToken).count() == 1


def test_send_to_user_does_nothing_when_push_is_not_configured(db_session, member):
    db_session.add(DeviceToken(user_id=member.id, token=TOKEN_A))
    db_session.commit()

    result = push.send_to_user(db_session, member.id, "Hello")

    assert result.sent == 0 and "not configured" in result.detail


def test_committed_notifications_trigger_a_push_and_rolled_back_ones_do_not(db_session, member, monkeypatch):
    delivered = []
    monkeypatch.setattr(push, "deliver_async", lambda items: delivered.append(list(items)))

    db_session.add(Notification(user_id=member.id, title="Rolled back", body="x"))
    db_session.flush()
    db_session.rollback()
    db_session.add(Notification(user_id=member.id, title="Kept", body="Body text"))
    db_session.commit()

    assert delivered == [[(member.id, "Kept", "Body text")]]


def test_admin_test_push_explains_when_no_device_is_registered(client, db_session, admin):
    configure_push(db_session)

    response = client.post("/api/admin/settings/push/test", headers=auth_headers(admin))

    assert response.json()["ok"] is False
    assert "Android app" in response.json()["detail"]


def test_admin_test_push_reports_success(client, db_session, admin, monkeypatch):
    configure_push(db_session)
    db_session.add(DeviceToken(user_id=admin.id, token=TOKEN_A))
    db_session.commit()
    use_session(monkeypatch, FakeSession([FakeResponse()]))

    response = client.post("/api/admin/settings/push/test", headers=auth_headers(admin))

    assert response.json() == {"ok": True, "detail": "Test notification sent to 1 device(s)"}
