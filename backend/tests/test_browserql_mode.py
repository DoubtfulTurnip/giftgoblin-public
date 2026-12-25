import json
import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))
import tasks as worker_tasks  # noqa: E402

PRODUCT_URL = "https://www.mightyape.co.nz/mn/buy/mighty-ape-hairy-maclary-treasury-36616872/"

GOOD_HTML = (
    "<html><head><title>Buy Hairy Maclary Treasury | Mighty Ape NZ</title>"
    '<meta property="og:title" content="Hairy Maclary Treasury">'
    '<meta property="og:image" content="https://assets.example.com/a.jpeg">'
    '<meta property="product:price:amount" content="22.99">'
    '<meta property="product:price:currency" content="NZD">'
    "</head><body><h1>Hairy Maclary Treasury</h1></body></html>"
)
BLOCKED_HTML = (
    '<html><head><title>mightyape.co.nz</title></head><body>'
    '<iframe src="https://geo.captcha-delivery.com/interstitial/?x=1"></iframe></body></html>'
)


class FakeResponse:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def bql_calls(monkeypatch):
    calls = []
    responses = []

    def fake_urlopen(request, timeout=None):
        calls.append({"url": request.full_url, "body": json.loads(request.data), "timeout": timeout})
        return FakeResponse(responses.pop(0))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    calls_with_responses = type("Calls", (), {"calls": calls, "responses": responses})
    return calls_with_responses


def _html_payload(html: str, errors=None) -> dict:
    payload = {"data": {"goto": {"status": 200}, "html": {"html": html}}}
    if errors:
        payload["errors"] = errors
    return payload


def _fetch(**overrides):
    kwargs = dict(
        proxy="residential",
        proxy_country="nz",
        mode="browserql",
        label="Browserless Cloud",
        timeout=150,
    )
    kwargs.update(overrides)
    return worker_tasks.scrape_metadata_with_browserless(
        PRODUCT_URL, "https://production-sfo.browserless.io", "tok", **kwargs
    )


def test_browserql_posts_to_bql_endpoint_with_sticky_proxy(bql_calls):
    bql_calls.responses.append(_html_payload(GOOD_HTML))

    result = _fetch()

    call = bql_calls.calls[0]
    parsed = urllib.parse.urlparse(call["url"])
    query = urllib.parse.parse_qs(parsed.query)
    assert parsed.path == "/chromium/bql"
    assert query["token"] == ["tok"]
    assert query["proxy"] == ["residential"]
    assert query["proxyCountry"] == ["nz"]
    assert query["proxySticky"] == ["true"]
    assert "goto" in call["body"]["query"] and "html" in call["body"]["query"]
    assert "solve" not in call["body"]["query"]
    assert call["body"]["variables"] == {"u": PRODUCT_URL}
    assert result["title"] == "Hairy Maclary Treasury"
    assert result["price"] == 22.99


def test_browserql_without_proxy_sends_no_proxy_params(bql_calls):
    bql_calls.responses.append(_html_payload(GOOD_HTML))

    _fetch(proxy="", proxy_country="")

    query = urllib.parse.parse_qs(urllib.parse.urlparse(bql_calls.calls[0]["url"]).query)
    assert "proxy" not in query and "proxySticky" not in query and "proxyCountry" not in query


def test_browserql_retries_with_datadome_solve_when_first_page_is_blocked(bql_calls):
    bql_calls.responses.append(_html_payload(BLOCKED_HTML))
    bql_calls.responses.append(_html_payload(GOOD_HTML))

    result = _fetch()

    assert len(bql_calls.calls) == 2
    second = bql_calls.calls[1]["body"]["query"]
    assert "solve" in second and "datadome" in second
    assert result["title"] == "Hairy Maclary Treasury"


def test_browserql_accepts_html_when_goto_reports_a_timeout(bql_calls):
    bql_calls.responses.append(
        _html_payload(GOOD_HTML, errors=[{"message": "Timeout of 30,000ms reached waiting for page navigation"}])
    )

    result = _fetch()

    assert len(bql_calls.calls) == 1
    assert result["price"] == 22.99


def test_browserql_raises_when_still_blocked_after_solve(bql_calls):
    bql_calls.responses.append(_html_payload(BLOCKED_HTML))
    bql_calls.responses.append(_html_payload(BLOCKED_HTML))

    with pytest.raises(RuntimeError, match="still bot-protected"):
        _fetch()


def test_browserql_skips_solve_retry_when_time_is_nearly_spent(bql_calls):
    bql_calls.responses.append(_html_payload(BLOCKED_HTML))

    with pytest.raises(RuntimeError, match="still bot-protected"):
        _fetch(timeout=20)

    assert len(bql_calls.calls) == 1


def test_browserql_graphql_error_without_html_is_reported(bql_calls):
    bql_calls.responses.append({"errors": [{"message": "Proxy authentication failed"}], "data": None})

    with pytest.raises(RuntimeError, match="Proxy authentication failed"):
        _fetch()


def test_cloud_config_accepts_browserql_mode(monkeypatch):
    monkeypatch.setenv("BROWSERLESS_CLOUD_TOKEN", "tok")
    monkeypatch.setenv("BROWSERLESS_CLOUD_MODE", "browserql")
    assert worker_tasks._resolve_browserless_cloud_config()["mode"] == "browserql"


def test_cloud_config_still_rejects_unknown_mode(monkeypatch):
    monkeypatch.setenv("BROWSERLESS_CLOUD_TOKEN", "tok")
    monkeypatch.setenv("BROWSERLESS_CLOUD_MODE", "nonsense")
    assert worker_tasks._resolve_browserless_cloud_config()["mode"] == "content"


def test_admin_mode_select_offers_browserql():
    from app.core.app_settings import FETCH_TIER_SETTINGS

    entry = next(e for e in FETCH_TIER_SETTINGS if e["key"] == "browserless_cloud_mode")
    assert "browserql" in [o["value"] for o in entry["options"]]
