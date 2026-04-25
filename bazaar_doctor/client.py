from __future__ import annotations

import json
import time
from collections.abc import Iterable, Iterator
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bazaar_doctor import __version__
from bazaar_doctor._logging import get_logger
from bazaar_doctor.models import BazaarResource, JsonDict

DEFAULT_DISCOVERY_BASE_URL = "https://api.cdp.coinbase.com/platform/v2/x402/discovery"
DEFAULT_USER_AGENT = f"bazaar-doctor/{__version__} (+https://docs.cdp.coinbase.com/x402)"
SEARCH_LIMIT_CAP = 20
CATALOG_LIMIT_CAP = 1000
RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
HTTP_NOT_FOUND = 404

logger = get_logger()


class BazaarClientError(RuntimeError):
    """Raised when the CDP Bazaar discovery API returns an unrecoverable error."""


class BazaarClient:
    """CDP Bazaar discovery client using public, read-only endpoints.

    Adds retries with exponential backoff, configurable timeouts, and helper
    iterators for paginated catalog and merchant lookups.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_DISCOVERY_BASE_URL,
        *,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.5,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.user_agent = user_agent

    def search(
        self,
        query: str | None,
        *,
        limit: int = 10,
        network: str | None = None,
        max_usd_price: str | None = None,
        scheme: str | None = None,
        asset: str | None = None,
        pay_to: str | None = None,
        extensions: Iterable[str] | None = None,
    ) -> list[BazaarResource]:
        params: dict[str, Any] = {"limit": min(max(limit, 1), SEARCH_LIMIT_CAP)}
        if query:
            params["query"] = query
        if network:
            params["network"] = network
        if max_usd_price:
            params["maxUsdPrice"] = max_usd_price
        if scheme:
            params["scheme"] = scheme
        if asset:
            params["asset"] = asset
        if pay_to:
            params["payTo"] = pay_to
        if extensions:
            params["extensions"] = list(extensions)

        payload = self._get_json("/search", params)
        resources = payload.get("resources") or payload.get("items") or []
        return [BazaarResource.from_dict(resource) for resource in resources]

    def list_resources(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        type_filter: str | None = None,
    ) -> tuple[list[BazaarResource], JsonDict]:
        params: dict[str, Any] = {
            "limit": min(max(limit, 1), CATALOG_LIMIT_CAP),
            "offset": max(offset, 0),
        }
        if type_filter:
            params["type"] = type_filter
        payload = self._get_json("/resources", params)
        resources = payload.get("items") or payload.get("resources") or []
        pagination = payload.get("pagination") or {}
        return [BazaarResource.from_dict(resource) for resource in resources], pagination

    def iter_catalog(
        self,
        *,
        page_size: int = 100,
        max_resources: int | None = None,
        type_filter: str | None = None,
    ) -> Iterator[BazaarResource]:
        offset = 0
        seen = 0
        page_size = min(max(page_size, 1), CATALOG_LIMIT_CAP)
        while True:
            resources, pagination = self.list_resources(
                limit=page_size,
                offset=offset,
                type_filter=type_filter,
            )
            if not resources:
                return
            for resource in resources:
                yield resource
                seen += 1
                if max_resources is not None and seen >= max_resources:
                    return
            total = pagination.get("total")
            offset += len(resources)
            if total is not None and offset >= int(total):
                return
            if len(resources) < page_size:
                return

    def merchant(
        self,
        pay_to: str,
        *,
        limit: int = 25,
        offset: int = 0,
    ) -> list[BazaarResource]:
        params = {"payTo": pay_to, "limit": max(limit, 1), "offset": max(offset, 0)}
        try:
            payload = self._get_json("/merchant", params)
        except BazaarClientError as error:
            cause = error.__cause__
            if isinstance(cause, HTTPError) and cause.code == HTTP_NOT_FOUND:
                logger.info("Merchant %s has no indexed resources (404)", pay_to)
                return []
            raise
        resources = payload.get("resources") or payload.get("items") or []
        return [BazaarResource.from_dict(resource) for resource in resources]

    def _get_json(self, path: str, params: JsonDict) -> JsonDict:
        url = f"{self.base_url}{path}?{urlencode(params, doseq=True)}"
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": self.user_agent,
            },
        )
        attempts = 0
        last_error: Exception | None = None
        while attempts <= self.max_retries:
            attempts += 1
            try:
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    body = response.read().decode("utf-8")
                    logger.debug("Bazaar GET %s status=%s bytes=%s", url, response.getcode(), len(body))
                    return json.loads(body) if body else {}
            except HTTPError as error:
                last_error = error
                if error.code not in RETRYABLE_HTTP_STATUSES or attempts > self.max_retries:
                    raise BazaarClientError(
                        f"Bazaar request failed: {error.code} {error.reason} for {url}"
                    ) from error
                logger.info(
                    "Bazaar HTTP %s for %s; retrying (attempt %s/%s)",
                    error.code,
                    url,
                    attempts,
                    self.max_retries + 1,
                )
            except URLError as error:
                last_error = error
                if attempts > self.max_retries:
                    raise BazaarClientError(f"Bazaar request failed: {error.reason} for {url}") from error
                logger.info(
                    "Bazaar URL error for %s: %s; retrying (attempt %s/%s)",
                    url,
                    error.reason,
                    attempts,
                    self.max_retries + 1,
                )
            time.sleep(self.backoff_seconds * (2 ** (attempts - 1)))
        raise BazaarClientError(f"Bazaar request exhausted retries for {url}: {last_error}")


__all__ = [
    "DEFAULT_DISCOVERY_BASE_URL",
    "BazaarClient",
    "BazaarClientError",
]
