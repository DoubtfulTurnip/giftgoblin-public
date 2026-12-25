from unittest.mock import patch

from app.models.bug_report import BugReport
from .conftest import auth_headers, create_user


def test_feedback_page_does_not_retain_private_path_token_or_query(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    with patch("app.api.bugs.threading"):
        response = client.post("/api/bugs", data={
            "description": "Guest page did not work",
            "page_url": "https://example.test/santa/me/private-link-token?code=private-query#private-fragment",
        })
    assert response.status_code == 200
    report = db_session.query(BugReport).one()
    assert report.page_url == "/santa/me/:token"
    # The same protection applies to existing stored URLs returned to administrators.
    report.page_url = "https://example.test/share/older-private-token?private=1"
    db_session.commit()
    response = client.get("/api/admin/bugs", headers=auth_headers(admin))
    assert response.status_code == 200
    assert response.json()[0]["page_url"] == "/share/:token"

