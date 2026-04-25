from __future__ import annotations

import json

from bazaar_doctor.probe import probe_url
from tests.conftest import make_payment_required_header, write_response


def test_probe_payment_required_decodes_header(http_server):
    payload = {
        "x402Version": 2,
        "accepts": [
            {
                "scheme": "exact",
                "network": "eip155:84532",
                "payTo": "0xabc",
                "asset": "0xUSDC",
                "amount": "1000",
            }
        ],
    }

    def handler(_server, request):
        write_response(
            request,
            status=402,
            headers={
                "PAYMENT-REQUIRED": make_payment_required_header(payload),
                "Content-Type": "application/json",
            },
            body=b"{}",
        )

    http_server.set_handler(handler)
    result = probe_url(http_server.url("/paid"), max_retries=0, timeout_seconds=2)

    assert result.status == "payment_required"
    assert result.payment_required is True
    assert result.payment_header_present is True
    assert result.payment_requirements is not None
    assert result.payment_requirements.version == 2


def test_probe_payment_required_decodes_v1_body(http_server):
    payload = {
        "x402Version": 1,
        "accepts": [
            {
                "scheme": "exact",
                "network": "base-sepolia",
                "payTo": "0xabc",
                "asset": "0xUSDC",
                "amount": "1000",
            }
        ],
    }

    def handler(_server, request):
        write_response(
            request,
            status=402,
            headers={"Content-Type": "application/json"},
            body=json.dumps(payload).encode(),
        )

    http_server.set_handler(handler)
    result = probe_url(http_server.url("/paid-v1"), max_retries=0, timeout_seconds=2)

    assert result.status == "payment_required"
    assert result.payment_header_present is True
    assert result.payment_requirements is not None
    assert result.payment_requirements.header_name == "body"


def test_probe_alive_without_402(http_server):
    def handler(_server, request):
        write_response(
            request,
            status=200,
            body=b'{"ok": true}',
            headers={"Content-Type": "application/json"},
        )

    http_server.set_handler(handler)
    result = probe_url(http_server.url("/free"), max_retries=0)

    assert result.status == "alive"
    assert result.http_status == 200
    assert result.payment_required is False


def test_probe_retries_on_5xx_then_succeeds(http_server):
    counter: dict[str, int] = {"calls": 0}

    def handler(_server, request):
        counter["calls"] += 1
        if counter["calls"] == 1:
            write_response(request, status=503)
            return
        write_response(request, status=402, headers={"PAYMENT-REQUIRED": "{}"})

    http_server.set_handler(handler)
    result = probe_url(http_server.url("/flaky"), max_retries=2, backoff_seconds=0)

    assert counter["calls"] == 2
    assert result.status == "payment_required"
    assert result.attempts == 2


def test_probe_templated_urls_short_circuit():
    result = probe_url("https://example.com/api/news/type/:type", max_retries=0)

    assert result.status == "templated_url"


def test_probe_invalid_scheme():
    result = probe_url("ftp://example.com/", max_retries=0)

    assert result.status == "invalid_url"


def test_probe_unreachable(http_server):
    bad_url = http_server.url("/missing")
    http_server.stop()

    result = probe_url(bad_url, max_retries=0, timeout_seconds=1)

    assert result.status in {"unreachable", "timeout"}
