from __future__ import annotations

import io
import json

from bazaar_doctor.mcp import BazaarMCPClient


class _FakeResponse:
    def __init__(self, payload: dict | None = None, status: int = 200) -> None:
        body = "" if payload is None else json.dumps(payload)
        self._buffer = io.BytesIO(body.encode("utf-8"))
        self.status = status

    def read(self) -> bytes:
        return self._buffer.read()

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc) -> None:
        self._buffer.close()


def test_mcp_inspection_summarizes_search_resources(monkeypatch):
    calls: list[dict] = []
    responses = [
        _FakeResponse(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": "x402-discovery", "version": "1.0.0"},
                },
            }
        ),
        _FakeResponse(None, status=204),
        _FakeResponse(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "result": {
                    "tools": [
                        {"name": "search_resources", "inputSchema": {"properties": {"query": {}}}},
                        {"name": "proxy_tool_call", "inputSchema": {"properties": {"toolName": {}}}},
                    ]
                },
            }
        ),
        _FakeResponse(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "result": {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "nextStep": "Use proxy_tool_call.",
                                    "partialResults": False,
                                    "searchMethod": "hybrid",
                                    "tools": [
                                        {
                                            "name": "x402_get_weather",
                                            "description": "Weather API",
                                            "inputSchema": {
                                                "properties": {"parameters": {"type": "object"}}
                                            },
                                            "_meta": {
                                                "x402/payment-required": {
                                                    "x402Version": 2,
                                                    "accepts": [
                                                        {
                                                            "scheme": "exact",
                                                            "network": "eip155:8453",
                                                            "amount": "1000",
                                                        }
                                                    ],
                                                }
                                            },
                                        }
                                    ],
                                }
                            )
                        }
                    ]
                },
            }
        ),
    ]

    def fake_urlopen(request, timeout=None):
        calls.append(json.loads(request.data.decode("utf-8")))
        return responses.pop(0)

    monkeypatch.setattr("bazaar_doctor.mcp.urlopen", fake_urlopen)

    inspection = BazaarMCPClient("https://example.com/mcp").inspect_search(
        query="weather",
        limit=1,
    )

    payload = inspection.to_dict()
    assert [call["method"] for call in calls] == [
        "initialize",
        "notifications/initialized",
        "tools/list",
        "tools/call",
    ]
    assert payload["summary"]["mcp_ready"] is True
    assert payload["summary"]["search_result_count"] == 1
    assert payload["summary"]["payment_described_results"] == 1
    assert payload["summary"]["average_confidence"] == 100.0
    assert payload["summary"]["risk_counts"]["low_risk"] == 1
    assert payload["search"]["tools"][0]["networks"] == ["eip155:8453"]
    assert payload["search"]["tools"][0]["risk_level"] == "low_risk"
    assert payload["search"]["tools"][0]["badges"] == [
        "mcp_discovered",
        "mcp_payment_metadata",
        "cdp_supported_network",
        "cdp_supported_scheme",
        "mcp_input_schema",
    ]
