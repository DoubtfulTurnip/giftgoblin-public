import os
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))


@pytest.fixture
def tasks_module():
    import tasks

    return tasks


def _stub_requests(monkeypatch, head, get):
    calls = []

    def make(name, outcome):
        def call(url, **kwargs):
            calls.append(name)
            if isinstance(outcome, Exception):
                raise outcome
            return SimpleNamespace(status_code=outcome)
        return call

    fake_requests = SimpleNamespace(head=make("head", head), get=make("get", get))
    monkeypatch.setitem(sys.modules, "curl_cffi", SimpleNamespace(requests=fake_requests))
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", fake_requests)
    return calls


def test_a_working_head_request_is_enough(monkeypatch, tasks_module):
    calls = _stub_requests(monkeypatch, 200, 500)
    assert tasks_module._check_link("https://shop.example/a") == "ok"
    assert calls == ["head"]


def test_a_store_that_rejects_head_is_checked_with_get(monkeypatch, tasks_module):
    calls = _stub_requests(monkeypatch, 405, 200)
    assert tasks_module._check_link("https://shop.example/a") == "ok"
    assert calls == ["head", "get"]


def test_a_head_404_that_get_can_open_is_not_broken(monkeypatch, tasks_module):
    _stub_requests(monkeypatch, 404, 200)
    assert tasks_module._check_link("https://shop.example/a") == "ok"


@pytest.mark.parametrize("status", [404, 410])
def test_a_missing_page_is_broken(monkeypatch, tasks_module, status):
    _stub_requests(monkeypatch, status, status)
    assert tasks_module._check_link("https://shop.example/a") == "broken"


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_blocks_and_server_errors_cannot_prove_a_link_is_broken(monkeypatch, tasks_module, status):
    _stub_requests(monkeypatch, status, status)
    assert tasks_module._check_link("https://shop.example/a") == "unverified"


def test_a_domain_that_no_longer_exists_is_broken(monkeypatch, tasks_module):
    _stub_requests(monkeypatch, RuntimeError("Failed to perform, curl: (6) Could not resolve host: gone.example"),
                   RuntimeError("Could not resolve host: gone.example"))
    assert tasks_module._check_link("https://gone.example/a") == "broken"


def test_timeouts_cannot_prove_a_link_is_broken(monkeypatch, tasks_module):
    _stub_requests(monkeypatch, TimeoutError("Operation timed out"), TimeoutError("Operation timed out"))
    assert tasks_module._check_link("https://slow.example/a") == "unverified"


def _item(**overrides):
    values = dict(id=1, owner_id=7, title="Kettle", wishlist_id=3, url="https://shop.example/a",
                  url_status=None, url_last_checked=None, last_price_check=None, scraping_error=None,
                  price=None, image_url=None, description=None)
    values.update(overrides)
    return SimpleNamespace(**values)


def test_a_recent_price_success_proves_the_link_works(tasks_module):
    now = datetime.now(timezone.utc)
    assert tasks_module._recently_priced(_item(last_price_check=now - timedelta(days=2)), now)
    assert tasks_module._recently_priced(_item(last_price_check=(now - timedelta(days=2)).replace(tzinfo=None)), now)


def test_old_missing_or_failed_price_checks_prove_nothing(tasks_module):
    now = datetime.now(timezone.utc)
    assert not tasks_module._recently_priced(_item(last_price_check=now - timedelta(days=8)), now)
    assert not tasks_module._recently_priced(_item(last_price_check=None), now)
    assert not tasks_module._recently_priced(
        _item(last_price_check=now - timedelta(days=1), scraping_error="Could not retrieve price (failed)"), now)


def test_weekly_check_skips_priced_items_and_only_emails_about_broken_links(monkeypatch, tasks_module):
    now = datetime.now(timezone.utc)
    priced = _item(id=1, title="Priced", last_price_check=now - timedelta(days=1), url_status="broken")
    gone = _item(id=2, title="Gone")
    blocked = _item(id=3, title="Blocked", url_status="broken")
    verdicts = {"https://gone.example": ("broken", "site_gone"), "https://blocked.example": ("unverified", None)}
    gone.url, blocked.url = "https://gone.example", "https://blocked.example"
    checked = []

    def fake_check(url):
        checked.append(url)
        return verdicts[url]

    class FakeQuery:
        def __init__(self, rows):
            self.rows = rows

        def filter(self, *args):
            return self

        def all(self):
            return self.rows

        def first(self):
            return self.rows[0] if self.rows else None

    class FakeDb:
        committed = False

        def query(self, model):
            if model.__name__ == "Item":
                return FakeQuery([priced, gone, blocked])
            return FakeQuery([SimpleNamespace(email="owner@example.com", full_name="Owner", username="owner")])

        def commit(self):
            self.committed = True

        def close(self):
            pass

    db = FakeDb()
    sent = []
    monkeypatch.setattr(tasks_module, "SessionLocal", lambda: db)
    monkeypatch.setattr(tasks_module, "_inspect_link", fake_check)
    monkeypatch.setattr(tasks_module, "send_email", SimpleNamespace(delay=lambda *args: sent.append(args)))

    result = tasks_module.check_item_urls.run()

    assert checked == ["https://gone.example", "https://blocked.example"]
    assert (priced.url_status, gone.url_status, blocked.url_status) == ("ok", "broken", None)
    assert result == {"checked": 3, "broken": 1}
    assert db.committed and len(sent) == 1
    assert "Gone" in sent[0][2] and "Blocked" not in sent[0][2] and "Priced" not in sent[0][2]
    assert "doesn't seem to exist" in sent[0][2]
    assert f"/wishlists/3?item=2" in sent[0][2]


def test_items_with_details_entered_by_hand_are_left_alone(tasks_module):
    assert not tasks_module._has_manual_details(_item())
    assert not tasks_module._has_manual_details(_item(description="  "))
    assert tasks_module._has_manual_details(_item(price=12.5))
    assert tasks_module._has_manual_details(_item(image_url="https://img.example/a.jpg"))
    assert tasks_module._has_manual_details(_item(description="Blue, size M"))


def test_inspect_link_says_why_a_link_is_broken(monkeypatch, tasks_module):
    _stub_requests(monkeypatch, 404, 404)
    assert tasks_module._inspect_link("https://shop.example/a") == ("broken", "page_missing")
    _stub_requests(monkeypatch, Exception("Could not resolve host: gone.example"), Exception("Could not resolve host"))
    assert tasks_module._inspect_link("https://gone.example/a") == ("broken", "site_gone")
