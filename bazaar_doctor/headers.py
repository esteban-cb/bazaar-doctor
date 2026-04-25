from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Iterable
from typing import Any

from bazaar_doctor.models import PaymentRequirements

PAYMENT_REQUIRED_HEADERS: tuple[str, ...] = ("PAYMENT-REQUIRED", "X-PAYMENT-REQUIRED")
PAYMENT_RESPONSE_HEADERS: tuple[str, ...] = ("PAYMENT-RESPONSE", "X-PAYMENT-RESPONSE")

REQUIRED_ACCEPT_FIELDS: tuple[str, ...] = ("scheme", "network", "payTo")
KNOWN_AMOUNT_FIELDS: tuple[str, ...] = (
    "amount",
    "maxAmountRequired",
    "price",
    "usdPrice",
    "maxUsdPrice",
)


class HeaderLookup:
    """Adapter for both ``email.message.Message`` and plain dict header containers."""

    def __init__(self, headers: Any):
        self._headers = headers

    def get(self, name: str) -> str | None:
        if self._headers is None:
            return None
        if hasattr(self._headers, "get"):
            value = self._headers.get(name)
            if value is None and hasattr(self._headers, "get_all"):
                values = self._headers.get_all(name) or []
                value = values[0] if values else None
            return value
        return None

    def find(self, candidates: Iterable[str]) -> tuple[str, str] | None:
        for name in candidates:
            value = self.get(name) or self.get(name.lower()) or self.get(name.title())
            if value:
                return name, value
        return None


def find_payment_required_header(headers: Any) -> tuple[str, str] | None:
    """Locate a PAYMENT-REQUIRED-style header regardless of casing or v1/v2 naming."""
    return HeaderLookup(headers).find(PAYMENT_REQUIRED_HEADERS)


def decode_payment_required(headers: Any) -> PaymentRequirements | None:
    """Decode the server's PAYMENT-REQUIRED header into a structured payload.

    Returns ``None`` if the header is absent. Returns a ``PaymentRequirements``
    object with ``decode_error`` set if the value is present but malformed so
    callers can still report partial information.
    """
    found = find_payment_required_header(headers)
    if not found:
        return None

    header_name, raw_value = found
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return PaymentRequirements(
            header_name=header_name,
            decode_error="empty header value",
        )

    payload, error = _decode_header_value(cleaned)
    if error:
        return PaymentRequirements(header_name=header_name, decode_error=error)

    accepts = _coerce_accepts(payload)
    version = _coerce_version(payload)
    return PaymentRequirements(
        version=version,
        accepts=accepts,
        raw=payload if isinstance(payload, dict) else {"value": payload},
        header_name=header_name,
    )


def decode_payment_required_body(body: bytes | None) -> PaymentRequirements | None:
    """Decode v1-style payment requirements from an HTTP 402 response body."""
    if not body:
        return None
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return PaymentRequirements(header_name="body", decode_error=f"invalid body JSON ({error})")

    accepts = _coerce_accepts(payload)
    version = _coerce_version(payload)
    return PaymentRequirements(
        version=version,
        accepts=accepts,
        raw=payload if isinstance(payload, dict) else {"value": payload},
        header_name="body",
    )


def validate_payment_requirements(
    requirements: PaymentRequirements | None,
) -> tuple[list[str], list[str]]:
    """Return ``(issues, recommendations)`` for a decoded payment requirements payload."""
    if requirements is None:
        return [], []
    if requirements.decode_error:
        return (
            [f"Could not decode {requirements.header_name}: {requirements.decode_error}."],
            ["Return a base64-encoded JSON object in the PAYMENT-REQUIRED header."],
        )

    issues: list[str] = []
    recommendations: list[str] = []

    if requirements.version is None:
        recommendations.append("Include `x402Version` in the PAYMENT-REQUIRED payload.")
    elif requirements.version not in (1, 2):
        issues.append(f"PAYMENT-REQUIRED advertises unsupported x402Version {requirements.version}.")

    if not requirements.accepts:
        issues.append("PAYMENT-REQUIRED payload does not include any `accepts` entries.")
        return issues, recommendations

    for index, accept in enumerate(requirements.accepts):
        prefix = f"PAYMENT-REQUIRED accepts[{index}]"
        for field_name in REQUIRED_ACCEPT_FIELDS:
            if not accept.get(field_name):
                issues.append(f"{prefix} is missing `{field_name}`.")
        if not any(accept.get(field_name) is not None for field_name in KNOWN_AMOUNT_FIELDS):
            issues.append(f"{prefix} does not advertise an amount or price.")
        if not accept.get("asset"):
            recommendations.append(
                f"{prefix} should include `asset` so buyers can verify what token they will pay."
            )
    return issues, recommendations


def _decode_header_value(value: str) -> tuple[Any, str | None]:
    if value.startswith("{") or value.startswith("["):
        try:
            return json.loads(value), None
        except json.JSONDecodeError as error:
            return None, f"invalid JSON ({error.msg})"
    try:
        decoded_bytes = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        return None, f"invalid base64 ({error})"
    try:
        text = decoded_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        return None, f"non-UTF8 payload ({error.reason})"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as error:
        return None, f"invalid JSON inside base64 ({error.msg})"


def _coerce_accepts(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        accepts = payload.get("accepts")
        if isinstance(accepts, list):
            return [dict(item) for item in accepts if isinstance(item, dict)]
        return []
    if isinstance(payload, list):
        return [dict(item) for item in payload if isinstance(item, dict)]
    return []


def _coerce_version(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    candidates = (payload.get("x402Version"), payload.get("version"))
    for candidate in candidates:
        if candidate is None:
            continue
        try:
            return int(candidate)
        except (TypeError, ValueError):
            continue
    return None
