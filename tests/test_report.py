from __future__ import annotations

import json

from bazaar_doctor.models import AuditResult, AuditRun, BazaarResource, ProbeResult, ScoreBreakdown
from bazaar_doctor.report import (
    render_json,
    render_markdown,
    render_ndjson,
    render_text,
)


def _make_run() -> AuditRun:
    score = ScoreBreakdown(liveness=30, payment=20, metadata=20, discoverability=15, agent_readiness=10)
    result = AuditResult(
        resource=BazaarResource(url="https://example.com/news"),
        score=score,
        probe=ProbeResult(status="payment_required", http_status=402, payment_required=True),
        issues=["something"],
        recommendations=["fix something"],
    )
    return AuditRun(
        source="test",
        results=[result],
        started_at="2026-04-25T00:00:00+00:00",
        finished_at="2026-04-25T00:00:01+00:00",
        threshold=80,
    )


def test_render_json_is_parsable():
    run = _make_run()

    payload = json.loads(render_json(run))

    assert payload["count"] == 1
    assert payload["summary"]["payable"] == 1
    assert payload["summary"]["average_confidence"] == 0.0
    assert "risk_counts" in payload["summary"]
    assert payload["results"][0]["risk_level"] == "unknown"
    assert payload["results"][0]["score"]["grade"] in {"A", "B", "C", "D", "F"}


def test_render_ndjson_emits_summary_then_results():
    run = _make_run()

    lines = render_ndjson(run).splitlines()

    assert json.loads(lines[0])["type"] == "summary"
    assert json.loads(lines[1])["type"] == "result"


def test_render_markdown_includes_table_header():
    run = _make_run()

    output = render_markdown(run)

    assert "| Score | Risk | Confidence | URL | Probe | Top Issue |" in output
    assert "https://example.com/news" in output


def test_render_text_includes_grade():
    run = _make_run()

    output = render_text(run)

    assert "[A]" in output or "[B]" in output
    assert "Risk:" in output
    assert "Audited services: 1" in output
