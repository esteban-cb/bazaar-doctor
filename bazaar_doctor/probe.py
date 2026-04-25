from __future__ import annotations

import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bazaar_doctor import __version__
from bazaar_doctor._logging import get_logger
from bazaar_doctor.headers import decode_payment_required, decode_payment_required_body
from bazaar_doctor.models import PaymentRequirements, ProbeResult

ALIVE_HTTP_STATUSES = frozenset({200, 201, 202, 204, 400, 401, 403, 405})
RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
DEFAULT_USER_AGENT = f"bazaar-doctor/{__version__} (+https://docs.cdp.coinbase.com/x402)"
PAYMENT_REQUIRED_STATUS = 402
METHOD_NOT_ALLOWED_STATUS = 405

logger = get_logger()


class _CountingRedirectHandler(HTTPRedirectHandler):
    """Tracks the redirect count for a single request."""

    def __init__(self) -> None:
        super().__init__()
        self.redirect_count = 0
        self.final_url: str | None = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        self.final_url = newurl
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def probe_url(
    url: str,
    *,
    timeout_seconds: float = 5.0,
    max_retries: int = 2,
    backoff_seconds: float = 0.5,
    method: str = "GET",
    follow_redirects: bool = True,
    user_agent: str = DEFAULT_USER_AGENT,
    body: bytes | None = None,
) -> ProbeResult:
    """Probe an x402 resource without attaching payment credentials.

    A 402 response with a decodable PAYMENT-REQUIRED header is the strongest
    liveness and protocol-compliance signal we can gather without paying.
    """
    if not url:
        return ProbeResult(status="invalid_url", error="empty resource URL")
    if _looks_templated(url):
        return ProbeResult(
            status="templated_url",
            error="URL contains template parameters; provide sample input before probing.",
            final_url=url,
        )
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return ProbeResult(
            status="invalid_url",
            error=f"unsupported URL scheme: {parsed.scheme!r}",
            final_url=url,
        )

    last_result: ProbeResult | None = None
    for attempt in range(1, max_retries + 2):
        result = _execute_request(
            url=url,
            method=method,
            timeout_seconds=timeout_seconds,
            follow_redirects=follow_redirects,
            user_agent=user_agent,
            body=body,
            attempt=attempt,
        )
        last_result = result
        if not _should_retry(result, attempt, max_retries):
            return result
        sleep_for = backoff_seconds * (2 ** (attempt - 1))
        logger.info(
            "Retrying probe url=%s attempt=%s status=%s sleep=%.2fs",
            url,
            attempt,
            result.status,
            sleep_for,
        )
        time.sleep(sleep_for)
    return last_result or ProbeResult(status="unknown", error="probe failed without result")


def _execute_request(
    *,
    url: str,
    method: str,
    timeout_seconds: float,
    follow_redirects: bool,
    user_agent: str,
    body: bytes | None,
    attempt: int,
) -> ProbeResult:
    redirect_handler = _CountingRedirectHandler()
    opener = build_opener(redirect_handler if follow_redirects else _NoRedirectHandler())
    request = Request(
        url,
        method=method,
        headers={
            "Accept": "application/json, */*;q=0.1",
            "User-Agent": user_agent,
        },
        data=body,
    )
    started = time.monotonic()
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            latency_ms = _latency_ms(started)
            status_code = response.getcode()
            requirements = decode_payment_required(response.headers)
            return ProbeResult(
                status="alive" if status_code in ALIVE_HTTP_STATUSES else "unexpected_status",
                http_status=status_code,
                method=method,
                latency_ms=latency_ms,
                payment_required=False,
                payment_header_present=requirements is not None,
                payment_requirements=requirements,
                redirect_count=redirect_handler.redirect_count,
                final_url=redirect_handler.final_url or url,
                attempts=attempt,
            )
    except HTTPError as error:
        latency_ms = _latency_ms(started)
        requirements = decode_payment_required(error.headers)
        if requirements is None and error.code == PAYMENT_REQUIRED_STATUS:
            requirements = decode_payment_required_body(error.read())
        if error.code == PAYMENT_REQUIRED_STATUS:
            return ProbeResult(
                status="payment_required",
                http_status=error.code,
                method=method,
                latency_ms=latency_ms,
                payment_required=True,
                payment_header_present=requirements is not None,
                payment_requirements=requirements,
                redirect_count=redirect_handler.redirect_count,
                final_url=redirect_handler.final_url or url,
                attempts=attempt,
            )
        if error.code == METHOD_NOT_ALLOWED_STATUS:
            return ProbeResult(
                status="method_not_allowed",
                http_status=error.code,
                method=method,
                latency_ms=latency_ms,
                error=str(error),
                payment_header_present=requirements is not None,
                payment_requirements=requirements,
                redirect_count=redirect_handler.redirect_count,
                final_url=redirect_handler.final_url or url,
                attempts=attempt,
            )
        return ProbeResult(
            status="alive" if error.code in ALIVE_HTTP_STATUSES else "http_error",
            http_status=error.code,
            method=method,
            latency_ms=latency_ms,
            error=str(error),
            payment_header_present=requirements is not None,
            payment_requirements=requirements,
            redirect_count=redirect_handler.redirect_count,
            final_url=redirect_handler.final_url or url,
            attempts=attempt,
        )
    except TimeoutError as error:
        return ProbeResult(
            status="timeout",
            method=method,
            latency_ms=_latency_ms(started),
            error=str(error),
            redirect_count=redirect_handler.redirect_count,
            final_url=redirect_handler.final_url or url,
            attempts=attempt,
        )
    except URLError as error:
        reason = getattr(error, "reason", error)
        status = "timeout" if isinstance(reason, (TimeoutError, socket.timeout)) else "unreachable"
        return ProbeResult(
            status=status,
            method=method,
            latency_ms=_latency_ms(started),
            error=str(reason),
            redirect_count=redirect_handler.redirect_count,
            final_url=redirect_handler.final_url or url,
            attempts=attempt,
        )


def _should_retry(result: ProbeResult, attempt: int, max_retries: int) -> bool:
    if attempt > max_retries:
        return False
    if result.status in {"timeout", "unreachable"}:
        return True
    return result.http_status in RETRYABLE_HTTP_STATUSES


def _latency_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _looks_templated(url: str) -> bool:
    path = urlparse(url).path
    return "/:" in path or "{" in path or "}" in path


class _NoRedirectHandler(HTTPRedirectHandler):
    """A handler that surfaces redirects as HTTPError instead of following them."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, msg, headers, fp)


__all__ = ["PaymentRequirements", "ProbeResult", "probe_url"]
