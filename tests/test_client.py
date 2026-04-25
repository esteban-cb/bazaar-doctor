from __future__ import annotations

import io
import json
from collections.abc import Iterable
from urllib.error import HTTPError

import pytest

from bazaar_doctor.client import BazaarClient, BazaarClientError


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._buffer = io.BytesIO(json.dumps(payload).encode("utf-8"))
        self._status = status

    def read(self) -> bytes:
        return self._buffer.read()

    def getcode(self) -> int:
        return self._status

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc) -> None:
        self._buffer.close()


def _patch_urlopen(monkeypatch, responses: Iterable[object]) -> list[str]:
    queue = list(responses)
    captured: list[str] = []

    def fake_urlopen(request, timeout=None):
        captured.append(request.full_url)
        next_response = queue.pop(0)
        if isinstance(next_response, Exception):
            raise next_response
        return next_response

    monkeypatch.setattr("bazaar_doctor.client.urlopen", fake_urlopen)
    return captured


def test_search_returns_resources(monkeypatch):
    payload = {
        "resources": [
            {
                "resource": "https://example.com/news",
                "type": "http",
                "x402Version": 2,
                "accepts": [{"scheme": "exact", "network": "eip155:8453", "payTo": "0x1"}],
                "metadata": {"description": "News API"},
                "lastUpdated": "2026-04-25",
            }
        ]
    }
    captured = _patch_urlopen(monkeypatch, [_FakeResponse(payload)])

    client = BazaarClient(max_retries=0)
    resources = client.search("crypto news", limit=5)

    assert len(resources) == 1
    assert resources[0].url == "https://example.com/news"
    assert "query=crypto" in captured[0]
    assert "limit=5" in captured[0]


def test_list_resources_handles_pagination(monkeypatch):
    payload = {
        "items": [
            {"resource": "https://example.com/a"},
            {"resource": "https://example.com/b"},
        ],
        "pagination": {"limit": 100, "offset": 0, "total": 4},
    }
    _patch_urlopen(monkeypatch, [_FakeResponse(payload)])

    client = BazaarClient(max_retries=0)
    resources, pagination = client.list_resources(limit=2, offset=0)

    assert [resource.url for resource in resources] == [
        "https://example.com/a",
        "https://example.com/b",
    ]
    assert pagination["total"] == 4


def test_iter_catalog_walks_pages(monkeypatch):
    page_one = {
        "items": [{"resource": "https://example.com/a"}, {"resource": "https://example.com/b"}],
        "pagination": {"limit": 2, "offset": 0, "total": 3},
    }
    page_two = {
        "items": [{"resource": "https://example.com/c"}],
        "pagination": {"limit": 2, "offset": 2, "total": 3},
    }
    _patch_urlopen(monkeypatch, [_FakeResponse(page_one), _FakeResponse(page_two)])

    client = BazaarClient(max_retries=0)
    urls = [resource.url for resource in client.iter_catalog(page_size=2)]

    assert urls == [
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
    ]


def test_get_json_retries_on_503(monkeypatch):
    error = HTTPError("https://example.com", 503, "Service Unavailable", {}, None)
    payload = {"items": []}
    _patch_urlopen(monkeypatch, [error, _FakeResponse(payload)])

    client = BazaarClient(max_retries=1, backoff_seconds=0)
    resources, _ = client.list_resources()

    assert resources == []


def test_merchant_returns_empty_on_404(monkeypatch):
    error = HTTPError("https://example.com", 404, "Not Found", {}, None)
    _patch_urlopen(monkeypatch, [error])

    client = BazaarClient(max_retries=0)
    resources = client.merchant("0xabc")

    assert resources == []


def test_get_json_raises_on_400(monkeypatch):
    error = HTTPError("https://example.com", 400, "Bad Request", {}, None)
    _patch_urlopen(monkeypatch, [error])

    client = BazaarClient(max_retries=0)
    with pytest.raises(BazaarClientError):
        client.merchant("not-an-address")
