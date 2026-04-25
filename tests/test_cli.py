from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bazaar_doctor.cli import EXIT_OK, EXIT_THRESHOLD_BREACH, main
from bazaar_doctor.mcp import MCPInspection
from bazaar_doctor.models import AuditRun, BazaarResource
from bazaar_doctor.scoring import audit_resource


@pytest.fixture()
def fake_search(monkeypatch):
    captured = {}

    def fake_search(self, query, **kwargs):
        captured["query"] = query
        captured["kwargs"] = kwargs
        return [
            BazaarResource(
                url="https://example.com/news",
                accepts=[
                    {
                        "scheme": "exact",
                        "network": "eip155:8453",
                        "payTo": "0x1",
                        "price": "$0.01",
                    }
                ],
                metadata={
                    "description": "News API used by agents to retrieve up-to-date crypto news",
                    "input": {"schema": {"properties": {"q": {"type": "string"}}}},
                    "output": {"example": {"items": []}},
                },
                resource_type="http",
                last_updated="2026-04-25T00:00:00Z",
                x402_version=2,
            )
        ]

    monkeypatch.setattr("bazaar_doctor.cli.BazaarClient.search", fake_search)
    return captured


def _stub_run_audit(resources, **kwargs):
    started = datetime.now(timezone.utc).isoformat()
    return AuditRun(
        source=kwargs.get("source", "single-url"),
        results=[audit_resource(resource, None) for resource in resources],
        started_at=started,
        finished_at=started,
        threshold=kwargs.get("threshold"),
    )


def test_cli_scan_outputs_json_and_returns_zero(fake_search, capsys):
    exit_code = main(
        [
            "scan",
            "--query",
            "crypto news",
            "--limit",
            "1",
            "--no-probe",
            "--output",
            "json",
        ]
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert exit_code == EXIT_OK
    assert payload["count"] == 1
    assert payload["results"][0]["resource"]["url"] == "https://example.com/news"


def test_cli_fail_under_returns_threshold_exit_code(fake_search, capsys):
    exit_code = main(
        [
            "scan",
            "--query",
            "crypto news",
            "--limit",
            "1",
            "--no-probe",
            "--output",
            "json",
            "--fail-under",
            "100",
        ]
    )

    capsys.readouterr()
    assert exit_code == EXIT_THRESHOLD_BREACH


def test_cli_url_subcommand(monkeypatch, capsys):
    monkeypatch.setattr("bazaar_doctor.cli.run_audit", _stub_run_audit)

    exit_code = main(
        [
            "url",
            "https://example.com/paid",
            "--no-probe",
            "--output",
            "json",
        ]
    )

    capsys.readouterr()
    assert exit_code == EXIT_OK


def test_cli_mcp_search_outputs_json(monkeypatch, capsys):
    def fake_inspect_search(self, **kwargs):
        return MCPInspection(
            endpoint="https://example.com/mcp",
            server_info={"name": "x402-discovery"},
            protocol_version="2025-03-26",
            tools=[{"name": "search_resources"}, {"name": "proxy_tool_call"}],
            search={
                "query": kwargs["query"],
                "partial_results": False,
                "search_method": "hybrid",
                "tools": [{"name": "x402_get_weather", "payment_required": True}],
            },
        )

    monkeypatch.setattr("bazaar_doctor.cli.BazaarMCPClient.inspect_search", fake_inspect_search)

    exit_code = main(
        [
            "mcp-search",
            "--query",
            "weather",
            "--limit",
            "1",
            "--output",
            "json",
        ]
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert exit_code == EXIT_OK
    assert payload["summary"]["mcp_ready"] is True
    assert payload["search"]["tools"][0]["name"] == "x402_get_weather"


def test_main_module_propagates_exit_code():
    project_root = Path(__file__).resolve().parent.parent
    completed = subprocess.run(
        [sys.executable, "-m", "bazaar_doctor", "--version"],
        cwd=str(project_root),
        env={"PATH": "/usr/bin", "PYTHONPATH": str(project_root)},
        capture_output=True,
        check=False,
    )
    assert completed.returncode == EXIT_OK
    assert b"bazaar-doctor" in completed.stdout
