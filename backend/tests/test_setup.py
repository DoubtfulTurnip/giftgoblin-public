def test_setup_status_requires_first_run(client):
    response = client.get("/api/auth/setup/status")

    assert response.status_code == 200
    assert response.json()["setup_required"] is True
    assert response.json()["user_count"] == 0


def test_initialize_setup_creates_admin_and_disables_second_run(client, monkeypatch):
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
    payload = response.json()
    assert payload["access_token"]
    assert payload["user"]["email"] == "admin@example.com"
    assert payload["user"]["is_admin"] is True

    status_response = client.get("/api/auth/setup/status")
    assert status_response.status_code == 200
    assert status_response.json()["setup_required"] is False
    assert status_response.json()["user_count"] == 1

    second_response = client.post(
        "/api/auth/setup/initialize",
        data={
            "email": "other@example.com",
            "username": "other",
            "password": "supersecret123",
        },
    )
    assert second_response.status_code == 400
