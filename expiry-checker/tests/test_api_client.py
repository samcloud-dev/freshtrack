"""The checker's api client, with urllib replaced so no network is used."""

import io
import urllib.error
from datetime import date

import api_client
import pytest


def test_due_items_sends_the_date_and_returns_the_items(monkeypatch):
    asked_for = []

    def fake_urlopen(request, timeout):
        asked_for.append(request.full_url)
        return io.BytesIO(b'{"items": [{"name": "Test milk"}]}')

    monkeypatch.setattr(api_client.urllib.request, "urlopen", fake_urlopen)

    items = api_client.ApiClient("http://api.test").due_items(date(2026, 12, 15))

    assert asked_for == ["http://api.test/items/due?today=2026-12-15"]
    assert items == [{"name": "Test milk"}]


def test_api_down_raises_an_error_not_an_empty_list(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(api_client.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(api_client.ApiError):
        api_client.ApiClient("http://api.test").due_items(date(2026, 12, 15))


def test_nothing_due_returns_an_empty_list(monkeypatch):
    monkeypatch.setattr(
        api_client.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(b'{"items": []}'),
    )

    assert api_client.ApiClient("http://api.test").due_items(date(2026, 12, 15)) == []


@pytest.mark.parametrize("answer", [b'{"items": null}', b"[]", b"{}", b"not json"])
def test_unusable_answer_raises_an_error(monkeypatch, answer):
    monkeypatch.setattr(
        api_client.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(answer),
    )

    with pytest.raises(api_client.ApiError):
        api_client.ApiClient("http://api.test").due_items(date(2026, 12, 15))
