from __future__ import annotations

import base64
import json

from bazaar_doctor.headers import (
    decode_payment_required,
    decode_payment_required_body,
    find_payment_required_header,
    validate_payment_requirements,
)


def _encode(payload: dict) -> str:
    return base64.b64encode(json.dumps(payload).encode()).decode()


def test_find_payment_required_header_handles_v1_and_v2():
    headers_v2 = {"PAYMENT-REQUIRED": "abc"}
    headers_v1 = {"X-PAYMENT-REQUIRED": "abc"}
    assert find_payment_required_header(headers_v2) == ("PAYMENT-REQUIRED", "abc")
    assert find_payment_required_header(headers_v1) == ("X-PAYMENT-REQUIRED", "abc")


def test_decode_payment_required_returns_none_when_absent():
    assert decode_payment_required({}) is None


def test_decode_payment_required_decodes_base64_payload():
    payload = {
        "x402Version": 2,
        "accepts": [
            {
                "scheme": "exact",
                "network": "eip155:8453",
                "asset": "0xUSDC",
                "amount": "1000",
                "payTo": "0xabc",
            }
        ],
    }
    headers = {"PAYMENT-REQUIRED": _encode(payload)}

    requirements = decode_payment_required(headers)

    assert requirements is not None
    assert requirements.present
    assert requirements.version == 2
    assert requirements.accepts[0]["scheme"] == "exact"


def test_decode_payment_required_handles_raw_json():
    payload = {"x402Version": 1, "accepts": []}
    headers = {"X-PAYMENT-REQUIRED": json.dumps(payload)}

    requirements = decode_payment_required(headers)

    assert requirements is not None
    assert requirements.version == 1
    assert requirements.header_name == "X-PAYMENT-REQUIRED"


def test_decode_payment_required_reports_decode_errors():
    headers = {"PAYMENT-REQUIRED": "not-base64"}

    requirements = decode_payment_required(headers)

    assert requirements is not None
    assert requirements.decode_error is not None
    assert not requirements.present


def test_decode_payment_required_body_supports_v1_body_payload():
    payload = {
        "x402Version": 1,
        "accepts": [
            {
                "scheme": "exact",
                "network": "base-sepolia",
                "asset": "0xUSDC",
                "amount": "1000",
                "payTo": "0xabc",
            }
        ],
    }

    requirements = decode_payment_required_body(json.dumps(payload).encode())

    assert requirements is not None
    assert requirements.version == 1
    assert requirements.header_name == "body"
    assert requirements.accepts[0]["network"] == "base-sepolia"


def test_validate_payment_requirements_flags_missing_fields():
    payload = {
        "x402Version": 2,
        "accepts": [
            {"scheme": "exact"},
            {"scheme": "exact", "network": "eip155:8453", "payTo": "0xabc"},
        ],
    }
    headers = {"PAYMENT-REQUIRED": _encode(payload)}
    requirements = decode_payment_required(headers)

    issues, recommendations = validate_payment_requirements(requirements)

    assert any("network" in issue for issue in issues)
    assert any("payTo" in issue for issue in issues)
    assert any("amount" in issue for issue in issues)
    assert any("asset" in recommendation for recommendation in recommendations)


def test_validate_payment_requirements_passes_clean_payload():
    payload = {
        "x402Version": 2,
        "accepts": [
            {
                "scheme": "exact",
                "network": "eip155:8453",
                "payTo": "0xabc",
                "asset": "0xUSDC",
                "amount": "1000",
            }
        ],
    }
    headers = {"PAYMENT-REQUIRED": _encode(payload)}
    requirements = decode_payment_required(headers)

    issues, _ = validate_payment_requirements(requirements)

    assert issues == []
