import asyncio
import json
import os
import sys

import httpx
import pytest
import requests

from app.core import fetch_tier_check

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))

BASE = "http://firecrawl.example"
PRODUCT = "https://shop.example/products/example-lamp"
HTML = '''<html><head><title>Example</title><script type="application/ld+json">
{"@type":"Product","name":"Example lamp","image":"https://shop.example/lamp.png",
"offers":{"price":"19.95","priceCurrency":"USD"}}</script></head></html>'''


def test_readiness_prefers_current_endpoint_and_only_falls_back_on_404(monkeypatch):
    paths = []
    real_client = httpx.AsyncClient

    def handler(req):
        paths.append(req.url.path)
        return httpx.Response(404 if req.url.path == "/health/readiness" else 200)

    monkeypatch.setattr(fetch_tier_check.httpx, "AsyncClient", lambda **kw:
                        real_client(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(fetch_tier_check._test_firecrawl(BASE, None))
    assert result["ok"]
    assert paths == ["/health/readiness", "/v0/health/readiness"]


@pytest.mark.parametrize("status", [200, 401, 403, 429, 503])
def test_readiness_does_not_try_old_endpoint_for_current_status(monkeypatch, status):
    paths = []
    real_client = httpx.AsyncClient

    def handler(req):
        paths.append(req.url.path)
        return httpx.Response(status)

    monkeypatch.setattr(fetch_tier_check.httpx, "AsyncClient", lambda **kw:
                        real_client(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(fetch_tier_check._test_firecrawl(BASE, None))
    assert result["ok"] == (status == 200)
    assert paths == ["/health/readiness"]


def _response(status, body, content_type="application/json"):
    result = requests.Response()
    result.status_code = status
    result._content = body if isinstance(body, bytes) else json.dumps(body).encode()
    result.headers["Content-Type"] = content_type
    return result


def _scrape_response(version=2, page_status=200, html=HTML):
    return _response(200, {"success": True, "data": {
        "rawHtml" if version == 2 else "html": html,
        "metadata": {"sourceURL": PRODUCT, "statusCode": page_status},
    }})


def _mock_post(monkeypatch, responses):
    calls = []
    iterator = iter(responses)

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return next(iterator)

    monkeypatch.setattr(requests, "post", post)
    return calls


def test_v2_scrape_uses_ordinary_raw_html_and_extracts_structured_product_metadata(monkeypatch):
    import tasks
    calls = _mock_post(monkeypatch, [_scrape_response()])
    result = tasks.scrape_metadata_with_firecrawl(PRODUCT, BASE, "synthetic-key")
    assert result["title"] == "Example lamp"
    assert result["price"] == 19.95
    assert result["currency"] == "USD"
    assert len(calls) == 1
    endpoint, options = calls[0]
    assert endpoint == BASE + "/v2/scrape"
    assert options["json"] == {"url": PRODUCT, "formats": ["rawHtml"]}
    assert options["headers"]["Authorization"] == "Bearer synthetic-key"
    assert not options["allow_redirects"]


def test_explicit_missing_v2_route_falls_back_once_to_legacy(monkeypatch):
    import tasks
    missing = _response(404, b"<pre>Cannot POST /v2/scrape</pre>", "text/html")
    calls = _mock_post(monkeypatch, [missing, _scrape_response(version=1)])
    result = tasks.scrape_metadata_with_firecrawl(PRODUCT, BASE, None)
    assert result["title"] == "Example lamp"
    assert [endpoint for endpoint, _ in calls] == [BASE + "/v2/scrape", BASE + "/v1/scrape"]
    assert calls[1][1]["json"] == {"url": PRODUCT, "formats": ["html"]}
    assert "Authorization" not in calls[1][1]["headers"]


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_api_errors_never_retry_old_scrape_endpoint(monkeypatch, status):
    import tasks
    bad = _response(status, {"success": False, "error": "target or API error"})
    calls = _mock_post(monkeypatch, [bad])
    with pytest.raises(RuntimeError):
        tasks.scrape_metadata_with_firecrawl(PRODUCT, BASE, None)
    assert [endpoint for endpoint, _ in calls] == [BASE + "/v2/scrape"]


@pytest.mark.parametrize("status", [401, 403, 404, 429, 451, 503])
def test_target_refusal_stops_pipeline_without_trying_another_renderer(monkeypatch, status):
    import tasks
    calls = _mock_post(monkeypatch, [_scrape_response(page_status=status)])
    monkeypatch.setattr(tasks, "_resolve_firecrawl_config", lambda: (BASE, None))
    monkeypatch.setattr(tasks, "_resolve_fetch_tier_order", lambda: ["firecrawl", "browserless_cloud"])
    monkeypatch.setattr(tasks, "_try_shopify_shortcut", lambda _: {})
    monkeypatch.setattr(tasks, "_log_error", lambda *a, **kw: None)
    monkeypatch.setitem(tasks._TIER_RUNNERS, "browserless_cloud",
                        lambda _: pytest.fail("A target refusal must not try another renderer"))
    result = tasks._run_scraping_tiers(PRODUCT)
    assert result["_method"] == "failed"
    assert len(calls) == 1


@pytest.mark.parametrize("status", [401, 403, 404, 429, 451, 503])
def test_ambiguous_api_refusal_stops_pipeline_without_trying_another_renderer(monkeypatch, status):
    import tasks
    response = _response(status, {"success": False, "error": "target or API error"})
    calls = _mock_post(monkeypatch, [response])
    monkeypatch.setattr(tasks, "_resolve_firecrawl_config", lambda: (BASE, None))
    monkeypatch.setattr(tasks, "_resolve_fetch_tier_order", lambda: ["firecrawl", "browserless_cloud"])
    monkeypatch.setattr(tasks, "_try_shopify_shortcut", lambda _: {})
    monkeypatch.setattr(tasks, "_log_error", lambda *a, **kw: None)
    monkeypatch.setitem(tasks._TIER_RUNNERS, "browserless_cloud",
                        lambda _: pytest.fail("An ambiguous refusal must not try another renderer"))
    assert tasks._run_scraping_tiers(PRODUCT)["_method"] == "failed"
    assert [endpoint for endpoint, _ in calls] == [BASE + "/v2/scrape"]


def test_bot_challenge_stops_pipeline_without_trying_another_renderer(monkeypatch):
    import tasks
    _mock_post(monkeypatch, [_scrape_response(html="<title>Verify you are human</title>")])
    monkeypatch.setattr(tasks, "_resolve_firecrawl_config", lambda: (BASE, None))
    monkeypatch.setattr(tasks, "_resolve_fetch_tier_order", lambda: ["firecrawl", "browserless_cloud"])
    monkeypatch.setattr(tasks, "_try_shopify_shortcut", lambda _: {})
    monkeypatch.setattr(tasks, "_log_error", lambda *a, **kw: None)
    monkeypatch.setitem(tasks._TIER_RUNNERS, "browserless_cloud",
                        lambda _: pytest.fail("A verification challenge must not try another renderer"))
    assert tasks._run_scraping_tiers(PRODUCT)["_method"] == "failed"


def test_success_without_target_status_is_not_treated_as_verified_html(monkeypatch):
    import tasks
    response = _response(200, {"success": True, "data": {"rawHtml": HTML}})
    calls = _mock_post(monkeypatch, [response])
    with pytest.raises(RuntimeError):
        tasks.scrape_metadata_with_firecrawl(PRODUCT, BASE, None)
    assert len(calls) == 1
