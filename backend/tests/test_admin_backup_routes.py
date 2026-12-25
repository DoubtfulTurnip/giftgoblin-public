from app.core import backup_store
from tests.conftest import auth_headers, create_user


def test_backup_routes_require_admin(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "ROOT", tmp_path)
    member = auth_headers(create_user(db_session, "member@example.test", "member"))
    calls = [("get", "/backup/list", {}), ("post", "/backup", {}),
             ("post", "/backup/import?filename=test.tar.gz", {"content": b"bad"}),
             ("get", "/backup/download/test.tar.gz", {}),
             ("post", "/backup/restore/test.tar.gz", {}),
             ("put", "/backup/pin/test.tar.gz", {"json": {"pinned": True}}),
             ("delete", "/backup/test.tar.gz", {})]
    for method, url, payload in calls:
        assert client.request(method, "/api/admin" + url, **payload).status_code == 401
        assert client.request(method, "/api/admin" + url, headers=member, **payload).status_code == 403
    assert list(tmp_path.iterdir()) == []


def test_admin_invalid_upload_and_legacy_archive_actions(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "ROOT", tmp_path)
    admin = auth_headers(create_user(db_session, "admin@example.test", "admin", is_admin=True))
    response = client.post("/api/admin/backup/import", params={"filename": "test.tar.gz"},
                           headers=admin, content=b"example")
    assert response.status_code == 422
    assert client.get("/api/admin/backup/list", headers=admin).json() == {"backups": []}
    archive = tmp_path / "legacy.tar.gz"
    archive.write_bytes(b"fixture backup")
    assert client.get("/api/admin/backup/download/legacy.tar.gz", headers=admin).content == archive.read_bytes()
    assert client.put("/api/admin/backup/pin/legacy.tar.gz", headers=admin, json={"pinned": True}).status_code == 200
    info = client.get("/api/admin/backup/list", headers=admin).json()["backups"][0]
    assert info["origin"] == "unknown" and info["pinned"] and info["verified_at"] is None
    assert client.delete("/api/admin/backup/legacy.tar.gz", headers=admin).status_code == 200
    assert not archive.exists()
