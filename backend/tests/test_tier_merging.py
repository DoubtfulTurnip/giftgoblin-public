import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))


@pytest.fixture
def tasks_module(monkeypatch):
    import tasks

    monkeypatch.setattr(tasks, "_resolve_fetch_tier_order", lambda: ["first", "second", "third"])
    monkeypatch.setattr(tasks, "_try_shopify_shortcut", lambda url, html=None: {})
    return tasks


def _runners(monkeypatch, tasks, **results):
    calls = []

    def make(name, result):
        def runner(url):
            calls.append(name)
            return result
        return runner

    monkeypatch.setattr(tasks, "_TIER_RUNNERS", {name: make(name, result) for name, result in results.items()})
    return calls


def test_price_check_keeps_going_when_a_tier_finds_a_title_but_no_price(monkeypatch, tasks_module):
    calls = _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "_method": "first"},
        second={"title": "Kettle", "price": 49.5, "currency": "NZD", "_method": "second"},
        third={"price": 1.0, "_method": "third"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle", required=("price",))

    assert result["price"] == 49.5 and result["currency"] == "NZD"
    assert result["_method"] == "second"
    assert calls == ["first", "second"]


def test_a_complete_first_result_stops_the_search(monkeypatch, tasks_module):
    calls = _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "price": 20.0, "image_url": "https://img/k.jpg", "_method": "first"},
        second={"title": "Other", "_method": "second"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle")

    assert result["_method"] == "first"
    assert calls == ["first"]


def test_product_details_fill_gaps_from_later_tiers_without_overwriting(monkeypatch, tasks_module):
    _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "price": 20.0, "currency": "NZD", "_method": "first"},
        second={"title": "Different title", "price": 99.0, "currency": "USD", "image_url": "https://img/k.jpg",
                "description": "Boils water", "_method": "second"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle")

    assert result["title"] == "Kettle"
    assert result["price"] == 20.0 and result["currency"] == "NZD"
    assert result["image_url"] == "https://img/k.jpg"
    assert result["description"] == "Boils water"
    assert result["_method"] == "first"


def test_price_never_borrows_another_tiers_currency(monkeypatch, tasks_module):
    _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "currency": "USD", "_method": "first"},
        second={"price": 30.0, "currency": "AUD", "price_min": 25.0, "price_max": 30.0, "_method": "second"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle", required=("price",))

    assert (result["price"], result["currency"]) == (30.0, "AUD")
    assert (result["price_min"], result["price_max"]) == (25.0, 30.0)


def test_page_not_found_stops_everything_when_nothing_was_found(monkeypatch, tasks_module):
    calls = _runners(
        monkeypatch, tasks_module,
        first={"_method": "failed", "_error": "HTTP 404"},
        second={"price": 5.0, "_method": "second"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/gone", required=("price",))

    assert result["_method"] == "failed" and result["_error"] == "HTTP 404"
    assert calls == ["first"]


def test_page_not_found_after_partial_data_returns_the_partial_data(monkeypatch, tasks_module):
    calls = _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "_method": "first"},
        second={"_method": "failed", "_error": "HTTP 404"},
        third={"price": 5.0, "_method": "third"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle", required=("price",))

    assert result["title"] == "Kettle" and "price" not in result
    assert calls == ["first", "second"]


def test_exhausted_tiers_return_the_partial_result_with_what_was_tried(monkeypatch, tasks_module):
    _runners(
        monkeypatch, tasks_module,
        first={"title": "Kettle", "_method": "first"},
        second=None,
        third={"description": "Boils water", "_method": "third"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle", required=("price",))

    assert result["title"] == "Kettle" and result["description"] == "Boils water"
    assert result["_method"] == "first"
    assert result["_tried"] == ["first", "second", "third"]


def test_nothing_found_reports_failure_and_every_tier_tried(monkeypatch, tasks_module):
    _runners(monkeypatch, tasks_module, first=None, second=None, third=None)

    result = tasks_module._run_scraping_tiers("https://shop.example/kettle", required=("price",))

    assert result == {"_method": "failed", "_tried": ["first", "second", "third"]}


def test_shopify_result_missing_the_price_is_completed_by_a_tier(monkeypatch, tasks_module):
    monkeypatch.setattr(
        tasks_module, "_try_shopify_shortcut",
        lambda url, html=None: {"title": "Tee", "image_url": "https://img/t.jpg", "_method": "shopify_json"},
    )
    calls = _runners(
        monkeypatch, tasks_module,
        first={"title": "Tee", "price": 35.0, "currency": "NZD", "_method": "first"},
    )

    result = tasks_module._run_scraping_tiers("https://shop.example/products/tee", required=("price",))

    assert result["price"] == 35.0 and result["image_url"] == "https://img/t.jpg"
    assert result["_method"] == "first"
    assert calls == ["first"]


def test_complete_shopify_result_skips_every_tier(monkeypatch, tasks_module):
    monkeypatch.setattr(
        tasks_module, "_try_shopify_shortcut",
        lambda url, html=None: {"title": "Tee", "price": 35.0, "image_url": "https://img/t.jpg",
                                "_method": "shopify_json"},
    )
    calls = _runners(monkeypatch, tasks_module, first={"price": 1.0, "_method": "first"})

    result = tasks_module._run_scraping_tiers("https://shop.example/products/tee")

    assert result["_method"] == "shopify_json"
    assert calls == []
