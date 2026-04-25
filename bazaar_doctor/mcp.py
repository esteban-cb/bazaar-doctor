from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from bazaar_doctor import __version__
from bazaar_doctor.scoring import CDP_SUPPORTED_NETWORK_IDS, CDP_SUPPORTED_SCHEMES

DEFAULT_MCP_URL = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/mcp"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
DEFAULT_USER_AGENT = f"bazaar-doctor/{__version__} (+https://docs.cdp.coinbase.com/x402)"
SEARCH_TOOL_NAME = "search_resources"
PROXY_TOOL_NAME = "proxy_tool_call"
MCP_HIGH_RISK_CONFIDENCE_THRESHOLD = 70
MCP_MEDIUM_RISK_CONFIDENCE_THRESHOLD = 90


class BazaarMCPError(RuntimeError):
    """Raised when the Bazaar MCP server cannot satisfy a safe inspection request."""


@dataclass(frozen=True)
class MCPInspection:
    endpoint: str
    server_info: dict[str, Any]
    protocol_version: str | None
    tools: list[dict[str, Any]]
    search: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        search_tools = self.search.get("tools", [])
        confidences = [int(tool.get("confidence_score", 0)) for tool in search_tools]
        risk_counts = {
            risk_level: sum(1 for tool in search_tools if tool.get("risk_level") == risk_level)
            for risk_level in ("low_risk", "medium_risk", "high_risk", "not_agent_ready")
        }
        return {
            "endpoint": self.endpoint,
            "server_info": self.server_info,
            "protocol_version": self.protocol_version,
            "tools": self.tools,
            "search": self.search,
            "summary": {
                "mcp_ready": self.mcp_ready,
                "tool_count": len(self.tools),
                "search_result_count": len(self.search.get("tools", [])),
                "average_confidence": (
                    round(sum(confidences) / len(confidences), 1) if confidences else 0.0
                ),
                "risk_counts": risk_counts,
                "has_search_resources": any(tool.get("name") == SEARCH_TOOL_NAME for tool in self.tools),
                "has_proxy_tool_call": any(tool.get("name") == PROXY_TOOL_NAME for tool in self.tools),
                "payment_described_results": sum(
                    1 for tool in search_tools if tool.get("payment_required")
                ),
                "partial_results": self.search.get("partial_results"),
                "search_method": self.search.get("search_method"),
            },
        }

    @property
    def mcp_ready(self) -> bool:
        tool_names = {str(tool.get("name")) for tool in self.tools}
        return SEARCH_TOOL_NAME in tool_names and PROXY_TOOL_NAME in tool_names


class BazaarMCPClient:
    """Minimal Streamable HTTP MCP client for the public Bazaar discovery server.

    This deliberately implements only the safe read-only calls Bazaar Doctor needs:
    initialize, tools/list, and tools/call(search_resources). Paid proxy execution
    is left to wallet-enabled x402 MCP clients.
    """

    def __init__(
        self,
        endpoint: str = DEFAULT_MCP_URL,
        *,
        timeout_seconds: float = 10.0,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.endpoint = endpoint
        self.timeout_seconds = timeout_seconds
        self.user_agent = user_agent
        self._request_id = 0

    def inspect_search(
        self,
        *,
        query: str | None = None,
        limit: int | None = None,
        network: str | None = None,
        scheme: str | None = None,
        asset: str | None = None,
        pay_to: str | None = None,
        max_usd_price: str | None = None,
        extensions: list[str] | None = None,
    ) -> MCPInspection:
        initialized = self._rpc(
            "initialize",
            {
                "protocolVersion": DEFAULT_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "bazaar-doctor", "version": __version__},
            },
        )
        self._notify("notifications/initialized")
        listed = self._rpc("tools/list", {})

        arguments: dict[str, Any] = {}
        for key, value in {
            "query": query,
            "limit": limit,
            "network": network,
            "scheme": scheme,
            "asset": asset,
            "payTo": pay_to,
            "maxUsdPrice": max_usd_price,
            "extensions": extensions,
        }.items():
            if value is not None:
                arguments[key] = value

        search_result = self._rpc(
            "tools/call",
            {"name": SEARCH_TOOL_NAME, "arguments": arguments},
        )
        search_payload = _extract_tool_text_json(search_result)
        tools = [_summarize_mcp_tool(tool) for tool in listed.get("tools", [])]

        return MCPInspection(
            endpoint=self.endpoint,
            server_info=dict(initialized.get("serverInfo") or {}),
            protocol_version=initialized.get("protocolVersion"),
            tools=tools,
            search={
                "query": query,
                "arguments": arguments,
                "next_step": search_payload.get("nextStep"),
                "partial_results": search_payload.get("partialResults"),
                "search_method": search_payload.get("searchMethod"),
                "tools": [_summarize_search_result(tool) for tool in search_payload.get("tools", [])],
            },
        )

    def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params,
        }
        response = self._post(payload, allow_empty=False)
        if "error" in response:
            raise BazaarMCPError(f"MCP {method} failed: {response['error']}")
        result = response.get("result")
        if not isinstance(result, dict):
            raise BazaarMCPError(f"MCP {method} returned an invalid result")
        return result

    def _notify(self, method: str) -> None:
        self._post({"jsonrpc": "2.0", "method": method, "params": {}}, allow_empty=True)

    def _post(self, payload: dict[str, Any], *, allow_empty: bool) -> dict[str, Any]:
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "User-Agent": self.user_agent,
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read().decode("utf-8")
                if not body and allow_empty:
                    return {}
                return _decode_mcp_body(body)
        except HTTPError as error:
            body = error.read().decode("utf-8", "replace")
            raise BazaarMCPError(f"MCP request failed: HTTP {error.code} {body}") from error
        except (URLError, TimeoutError) as error:
            raise BazaarMCPError(f"MCP request failed: {error}") from error


def _decode_mcp_body(body: str) -> dict[str, Any]:
    body = body.strip()
    if not body:
        return {}
    if body.startswith("data:"):
        data_lines = [line.removeprefix("data:").strip() for line in body.splitlines()]
        body = "\n".join(line for line in data_lines if line)
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise BazaarMCPError(f"MCP returned invalid JSON: {error}") from error
    if not isinstance(payload, dict):
        raise BazaarMCPError("MCP returned a non-object JSON response")
    return payload


def _extract_tool_text_json(result: dict[str, Any]) -> dict[str, Any]:
    content = result.get("content")
    if not isinstance(content, list) or not content:
        raise BazaarMCPError("search_resources returned no content")
    first = content[0]
    if not isinstance(first, dict) or not isinstance(first.get("text"), str):
        raise BazaarMCPError("search_resources did not return JSON text content")
    try:
        payload = json.loads(first["text"])
    except json.JSONDecodeError as error:
        raise BazaarMCPError(f"search_resources returned invalid JSON text: {error}") from error
    if not isinstance(payload, dict):
        raise BazaarMCPError("search_resources returned a non-object payload")
    return payload


def _summarize_mcp_tool(tool: dict[str, Any]) -> dict[str, Any]:
    input_schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
    return {
        "name": tool.get("name"),
        "title": tool.get("title"),
        "description": tool.get("description"),
        "input_properties": sorted((input_schema.get("properties") or {}).keys()),
    }


def _summarize_search_result(tool: dict[str, Any]) -> dict[str, Any]:
    meta = tool.get("_meta") if isinstance(tool.get("_meta"), dict) else {}
    payment_required = meta.get("x402/payment-required")
    accepts = []
    if isinstance(payment_required, dict):
        accepts = [dict(accept) for accept in payment_required.get("accepts", []) if isinstance(accept, dict)]
    input_schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
    networks = sorted({str(accept.get("network")) for accept in accepts if accept.get("network")})
    schemes = sorted({str(accept.get("scheme")) for accept in accepts if accept.get("scheme")})
    has_input_schema = bool(input_schema.get("properties"))
    badges = _mcp_badges(payment_required, networks, schemes, has_input_schema)
    confidence_score = _mcp_confidence_score(badges, bool(payment_required), bool(tool.get("name")))
    return {
        "name": tool.get("name"),
        "description": tool.get("description"),
        "payment_required": bool(payment_required),
        "x402_version": payment_required.get("x402Version") if isinstance(payment_required, dict) else None,
        "accepts_count": len(accepts),
        "networks": networks,
        "schemes": schemes,
        "has_input_schema": has_input_schema,
        "input_properties": sorted((input_schema.get("properties") or {}).keys()),
        "risk_level": _mcp_risk_level(confidence_score, badges, bool(payment_required)),
        "confidence_score": confidence_score,
        "badges": badges,
    }


def _mcp_badges(
    payment_required: Any,
    networks: list[str],
    schemes: list[str],
    has_input_schema: bool,
) -> list[str]:
    badges = ["mcp_discovered"]
    if payment_required:
        badges.append("mcp_payment_metadata")
    if any(network.lower() in CDP_SUPPORTED_NETWORK_IDS for network in networks):
        badges.append("cdp_supported_network")
    if any(scheme.lower() in CDP_SUPPORTED_SCHEMES for scheme in schemes):
        badges.append("cdp_supported_scheme")
    if has_input_schema:
        badges.append("mcp_input_schema")
    return badges


def _mcp_confidence_score(
    badges: list[str],
    has_payment_required: bool,
    has_tool_name: bool,
) -> int:
    confidence = 100
    if not has_tool_name:
        confidence -= 30
    if not has_payment_required:
        confidence -= 35
    if "cdp_supported_network" not in badges:
        confidence -= 15
    if "cdp_supported_scheme" not in badges:
        confidence -= 15
    if "mcp_input_schema" not in badges:
        confidence -= 20
    return max(0, min(100, confidence))


def _mcp_risk_level(
    confidence_score: int,
    badges: list[str],
    has_payment_required: bool,
) -> str:
    if not has_payment_required or "mcp_input_schema" not in badges:
        return "not_agent_ready"
    if confidence_score < MCP_HIGH_RISK_CONFIDENCE_THRESHOLD:
        return "high_risk"
    if confidence_score < MCP_MEDIUM_RISK_CONFIDENCE_THRESHOLD:
        return "medium_risk"
    return "low_risk"


__all__ = [
    "DEFAULT_MCP_URL",
    "BazaarMCPClient",
    "BazaarMCPError",
    "MCPInspection",
]
