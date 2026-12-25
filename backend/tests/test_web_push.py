import base64
import json

import pytest

from app.core import push, web_push
from app.models.app_settings import AppSettings
from app.models.device_token import DeviceToken
from app.models.web_push_subscription import WebPushSubscription

from .conftest import TestingSessionLocal, auth_headers, create_user

ENDPOINT_A = "https://fcm.googleapis.com/fcm/send/aaaaaaaaaaaaaaaa"
ENDPOINT_B = "https://updates.push.services.mozilla.com/wpush/v2/bbbbbbbbbbbb"


def subscription(endpoint=ENDPOINT_A):
    return {"endpoint": endpoint, "keys": {"p256dh": "p" * 40, "auth": "a" * 20}}


@pytest.fixture
def member(db_session):
    return create_user(db_session, "member@example.com", "member")


@pytest.fixture
def other(db_session):
    return create_user(db_session, "other@example.com", "other")


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def add_subscription(db_session, user, endpoint=ENDPOINT_A):
    db_session.add(WebPushSubscription(user_id=user.id, endpoint=endpoint, p256dh="p" * 40, auth="a" * 20))
    db_session.commit()


def test_nothing_is_created_until_someone_asks_for_the_key(db_session):
    assert db_session.query(AppSettings).count() == 0


def test_public_key_is_generated_once_and_the_private_key_is_encrypted(client, db_session, member):
    first = client.get("/api/notifications/web-push/key", headers=auth_headers(member)).json()["public_key"]
    second = client.get("/api/notifications/web-push/key", headers=auth_headers(member)).json()["public_key"]

    assert first == second
    raw = base64.urlsafe_b64decode(first + "=" * (-len(first) % 4))
    assert len(raw) == 65 and raw[0] == 4

    db_session.expire_all()
    stored = db_session.query(AppSettings).filter(AppSettings.id == 1).one().vapid_private_key
    assert stored.startswith("enc:v1:") and "PRIVATE KEY" not in stored


def test_key_endpoint_needs_a_signed_in_user(client):
    assert client.get("/api/notifications/web-push/key").status_code in (401, 403)


@pytest.mark.parametrize("endpoint", [
    "https://fcm.googleapis.com/fcm/send/abc",
    "https://updates.push.services.mozilla.com/wpush/v2/abc",
    "https://wns2-par02p.notify.windows.com/w/?token=abc",
    "https://web.push.apple.com/abc",
])
def test_known_push_services_are_allowed(endpoint):
    assert web_push.is_allowed_endpoint(endpoint)


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/fcm/send/abc",
    "https://169.254.169.254/latest/meta-data",
    "https://localhost/abc",
    "https://evilgoogleapis.com/abc",
    "https://fcm.googleapis.com.evil.example/abc",
    "https://fcm.googleapis.com:8443/abc",
    "not a url",
])
def test_other_endpoints_are_refused(endpoint):
    assert not web_push.is_allowed_endpoint(endpoint)


def test_subscribing_to_an_unknown_host_is_rejected(client, member):
    response = client.post(
        "/api/notifications/web-push/subscription",
        headers=auth_headers(member),
        json=subscription("https://internal.example/hook"),
    )

    assert response.status_code == 400


def test_a_subscription_moves_to_the_latest_user(client, db_session, member, other):
    for user in (member, other):
        response = client.post("/api/notifications/web-push/subscription", headers=auth_headers(user), json=subscription())
        assert response.status_code == 200

    rows = db_session.query(WebPushSubscription).all()
    assert len(rows) == 1 and rows[0].user_id == other.id


def test_a_user_can_only_remove_their_own_subscription(client, db_session, member, other):
    add_subscription(db_session, member)
    body = {"endpoint": ENDPOINT_A}

    client.request("DELETE", "/api/notifications/web-push/subscription", headers=auth_headers(other), json=body)
    assert db_session.query(WebPushSubscription).count() == 1

    client.request("DELETE", "/api/notifications/web-push/subscription", headers=auth_headers(member), json=body)
    assert db_session.query(WebPushSubscription).count() == 0


def test_sending_posts_the_payload_to_each_browser(db_session, member, monkeypatch):
    web_push.get_public_key(db_session)
    add_subscription(db_session, member)
    add_subscription(db_session, member, ENDPOINT_B)
    calls = []
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: calls.append(kwargs))

    result = web_push.send_web_push_to_user(db_session, member.id, "Hello", "A gift was added")

    assert result.sent == 2 and result.ok
    assert {call["subscription_info"]["endpoint"] for call in calls} == {ENDPOINT_A, ENDPOINT_B}
    assert json.loads(calls[0]["data"]) == {"title": "Hello", "body": "A gift was added", "url": "/"}
    assert calls[0]["vapid_claims"]["sub"]


def test_gone_subscriptions_are_removed_and_other_errors_are_kept(db_session, member, monkeypatch):
    from pywebpush import WebPushException

    web_push.get_public_key(db_session)
    add_subscription(db_session, member)
    add_subscription(db_session, member, ENDPOINT_B)

    def fake(**kwargs):
        status = 410 if kwargs["subscription_info"]["endpoint"] == ENDPOINT_A else 500
        raise WebPushException("push failed", response=FakeResponse(status))

    monkeypatch.setattr("pywebpush.webpush", fake)

    result = web_push.send_web_push_to_user(db_session, member.id, "Hello")

    assert result.removed == 1 and result.failed == 1
    remaining = db_session.query(WebPushSubscription).all()
    assert [row.endpoint for row in remaining] == [ENDPOINT_B]


def test_sending_without_subscriptions_does_nothing(db_session, member):
    result = web_push.send_web_push_to_user(db_session, member.id, "Hello")

    assert result.sent == 0 and "No browsers" in result.detail


def test_committed_notifications_reach_phones_and_browsers(db_session, member, monkeypatch):
    calls = []
    monkeypatch.setattr("app.core.database.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(push, "send_to_user", lambda db, uid, title, body: calls.append(("phone", uid, title)))
    monkeypatch.setattr(web_push, "send_web_push_to_user", lambda db, uid, title, body: calls.append(("browser", uid, title)))

    push._deliver([(member.id, "Hello", "Body")])

    assert calls == [("phone", member.id, "Hello"), ("browser", member.id, "Hello")]


def test_browser_test_explains_when_this_browser_is_not_on(client, member):
    response = client.post("/api/notifications/test/browser", headers=auth_headers(member), json={})

    assert response.json()["ok"] is False
    assert "not turned on" in response.json()["detail"]


def test_browser_test_goes_only_to_the_given_browser(client, db_session, member, monkeypatch):
    web_push.get_public_key(db_session)
    add_subscription(db_session, member)
    add_subscription(db_session, member, ENDPOINT_B)
    calls = []
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: calls.append(kwargs))

    response = client.post(
        "/api/notifications/test/browser", headers=auth_headers(member), json={"endpoint": ENDPOINT_B}
    )

    assert response.json() == {"ok": True, "detail": "Test notification sent to this browser"}
    assert [call["subscription_info"]["endpoint"] for call in calls] == [ENDPOINT_B]


def test_browser_test_without_an_endpoint_reaches_every_browser(client, db_session, member, monkeypatch):
    web_push.get_public_key(db_session)
    add_subscription(db_session, member)
    add_subscription(db_session, member, ENDPOINT_B)
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: None)

    response = client.post("/api/notifications/test/browser", headers=auth_headers(member), json={})

    assert response.json() == {"ok": True, "detail": "Test notification sent to 2 browser(s)"}


def test_phone_test_never_touches_browsers(client, db_session, member, monkeypatch):
    from .test_push import configure_push

    web_push.get_public_key(db_session)
    configure_push(db_session)
    add_subscription(db_session, member)
    calls = []
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: calls.append(kwargs))

    response = client.post("/api/notifications/test/phone", headers=auth_headers(member))

    assert response.json()["ok"] is False
    assert "No phone is registered" in response.json()["detail"]
    assert calls == []


def test_phone_test_reports_success_for_a_registered_phone(client, db_session, member, monkeypatch):
    from . import test_push

    test_push.configure_push(db_session)
    db_session.add(DeviceToken(user_id=member.id, token=test_push.TOKEN_A))
    db_session.commit()
    test_push.use_session(monkeypatch, test_push.FakeSession([test_push.FakeResponse()]))

    response = client.post("/api/notifications/test/phone", headers=auth_headers(member))

    assert response.json() == {"ok": True, "detail": "Test notification sent to 1 phone(s)"}


def test_phone_test_says_when_the_server_has_no_firebase_key(client, db_session, member):
    db_session.add(DeviceToken(user_id=member.id, token="t" * 40))
    db_session.commit()

    response = client.post("/api/notifications/test/phone", headers=auth_headers(member))

    assert "Firebase key" in response.json()["detail"]


def test_admin_test_only_tries_android_devices(client, db_session, member, monkeypatch):
    from .test_push import configure_push

    member.is_admin = True
    db_session.commit()
    web_push.get_public_key(db_session)
    configure_push(db_session)
    add_subscription(db_session, member)
    calls = []
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: calls.append(kwargs))

    response = client.post("/api/admin/settings/push/test", headers=auth_headers(member))

    assert response.json()["ok"] is False
    assert "Android" in response.json()["detail"]
    assert calls == []
