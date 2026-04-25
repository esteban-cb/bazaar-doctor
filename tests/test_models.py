from __future__ import annotations

from bazaar_doctor.models import BazaarResource


def test_bazaar_resource_extracts_metadata_from_accept_extensions():
    raw = {
        "resource": "https://example.com/weather",
        "type": "http",
        "x402Version": 2,
        "description": "Weather forecast for any location via Open-Meteo",
        "accepts": [
            {
                "scheme": "exact",
                "network": "base",
                "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                "maxAmountRequired": "2000",
                "payTo": "0xabc",
                "extensions": {
                    "bazaar": {
                        "info": {
                            "input": {"type": "http", "method": "GET", "queryParams": {}},
                            "output": {"type": "json", "example": {"temperature": 72}},
                        },
                        "schema": {
                            "properties": {
                                "input": {"properties": {"method": {"type": "string"}}},
                                "output": {"properties": {"example": {"type": "object"}}},
                            }
                        },
                    }
                },
            }
        ],
    }

    resource = BazaarResource.from_dict(raw)

    assert resource.description == "Weather forecast for any location via Open-Meteo"
    assert resource.http_method == "GET"
    assert resource.metadata["input"]["method"] == "GET"
    assert resource.metadata["output"]["example"]["temperature"] == 72
    assert "inputSchema" in resource.metadata


def test_bazaar_resource_extracts_metadata_from_raw_extensions_output_schema():
    raw = {
        "resource": "https://example.com/weather",
        "type": "http",
        "extensions": {
            "outputSchema": {
                "input": {"type": "http", "method": "GET"},
                "output": {"type": "json", "example": {"ok": True}},
            }
        },
    }

    resource = BazaarResource.from_dict(raw)

    assert resource.http_method == "GET"
    assert resource.metadata["input"]["type"] == "http"
    assert resource.metadata["output"]["example"]["ok"] is True
