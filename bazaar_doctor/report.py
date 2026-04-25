from __future__ import annotations

import json
from collections.abc import Iterable

from bazaar_doctor._ui import render_grade
from bazaar_doctor.mcp import MCPInspection
from bazaar_doctor.models import AuditResult, AuditRun

OutputFormat = str  # "text" | "json" | "ndjson" | "markdown"
TEXT_PREVIEW_RESULTS = 5
TEXT_PREVIEW_TOP = 3


def render(run: AuditRun, output: OutputFormat) -> str:
    if output == "json":
        return render_json(run)
    if output == "ndjson":
        return render_ndjson(run)
    if output == "markdown":
        return render_markdown(run)
    return render_text(run)


def render_json(run: AuditRun) -> str:
    return json.dumps(run.to_dict(), indent=2, sort_keys=True)


def render_ndjson(run: AuditRun) -> str:
    lines = []
    summary = {
        "type": "summary",
        "source": run.source,
        "count": len(run.results),
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "threshold": run.threshold,
    }
    lines.append(json.dumps(summary, sort_keys=True))
    for result in run.results:
        payload = {"type": "result", **result.to_dict()}
        lines.append(json.dumps(payload, sort_keys=True))
    return "\n".join(lines)


def render_markdown(run: AuditRun) -> str:
    summary = run.to_dict()["summary"]
    lines = [
        "# Bazaar Doctor Report",
        "",
        f"- Source: `{run.source}`",
        f"- Audited services: **{len(run.results)}**",
        f"- Average score: **{summary['average_score']}/100**",
        f"- Average confidence: **{summary['average_confidence']}/100**",
        f"- Score range: {summary['min_score']}-{summary['max_score']}",
        f"- Risk counts: {_risk_counts_text(summary['risk_counts'])}",
        f"- Payment challenges observed: {summary['payable']}",
        f"- Settlement verified: {summary['settlement_verified']}",
        f"- Unreachable services: {summary['unreachable']}",
    ]
    if run.threshold is not None:
        lines.append(f"- Below threshold ({run.threshold}): {summary['below_threshold']}")
    lines.append("")
    lines.append("| Score | Risk | Confidence | URL | Probe | Top Issue |")
    lines.append("|------:|------|-----------:|-----|-------|-----------|")
    for result in sorted(run.results, key=lambda result: result.score.total):
        probe = result.probe
        probe_text = "not probed"
        if probe:
            details = [str(probe.status)]
            if probe.http_status:
                details.append(f"HTTP {probe.http_status}")
            if probe.latency_ms is not None:
                details.append(f"{probe.latency_ms}ms")
            probe_text = ", ".join(details)
        top_issue = result.issues[0] if result.issues else ""
        url_cell = _md_inline_code(result.resource.url)
        probe_cell = _md_escape(probe_text)
        issue_cell = _md_escape(top_issue)
        lines.append(
            f"| {result.score.total} {result.score.grade} | {result.risk_level} | "
            f"{result.confidence_score} | {url_cell} | {probe_cell} | {issue_cell} |"
        )
    return "\n".join(lines)


def render_text(run: AuditRun) -> str:
    results = sorted(run.results, key=lambda result: result.score.total)
    summary = run.to_dict()["summary"]
    lines = [
        "Bazaar Doctor",
        f"Source: {run.source}",
        f"Audited services: {len(results)}",
        "",
    ]

    if not results:
        lines.append("No services found.")
        return "\n".join(lines)

    lines.extend(
        [
            f"Average readiness score: {summary['average_score']}/100",
            f"Average confidence: {summary['average_confidence']}/100",
            f"Risk counts: {_risk_counts_text(summary['risk_counts'])}",
            f"Payment challenges observed: {summary['payable']}",
            f"Settlement verified: {summary['settlement_verified']}",
            f"Unreachable services: {summary['unreachable']}",
        ]
    )
    if run.threshold is not None:
        lines.append(f"Below threshold ({run.threshold}): {summary['below_threshold']}")
    lines.extend(["", "Lowest-scoring services"])

    for result in results[: min(TEXT_PREVIEW_RESULTS, len(results))]:
        lines.extend(_render_result(result))

    if len(results) > TEXT_PREVIEW_RESULTS:
        lines.extend(["", "Highest-scoring services"])
        for result in list(reversed(results))[: min(TEXT_PREVIEW_TOP, len(results))]:
            lines.extend(_render_result(result, compact=True))

    return "\n".join(lines)


def render_mcp_inspection(inspection: MCPInspection, output: OutputFormat) -> str:
    if output == "json":
        return json.dumps(inspection.to_dict(), indent=2, sort_keys=True)
    if output == "ndjson":
        return _render_mcp_ndjson(inspection)
    if output == "markdown":
        return _render_mcp_markdown(inspection)
    return _render_mcp_text(inspection)


def _render_mcp_text(inspection: MCPInspection) -> str:
    payload = inspection.to_dict()
    summary = payload["summary"]
    search = payload["search"]
    lines = [
        "Bazaar Doctor MCP Readiness",
        f"Endpoint: {payload['endpoint']}",
        f"Server: {payload['server_info'].get('name', 'unknown')}",
        f"MCP tools exposed: {summary['tool_count']}",
        f"search_resources present: {summary['has_search_resources']}",
        f"proxy_tool_call present: {summary['has_proxy_tool_call']}",
        f"Search results: {summary['search_result_count']}",
        f"Average confidence: {summary['average_confidence']}/100",
        f"Risk counts: {_risk_counts_text(summary['risk_counts'])}",
        f"Search method: {summary['search_method']}",
        f"Partial results: {summary['partial_results']}",
        "",
        "Agent-facing results",
    ]
    for tool in search.get("tools", [])[:5]:
        lines.extend(
            [
                "",
                f"- {tool.get('name')}",
                f"  Payment metadata: {tool.get('payment_required')} "
                f"({tool.get('accepts_count')} accepts)",
                f"  Risk: {tool.get('risk_level')} · confidence {tool.get('confidence_score')}/100",
                f"  Networks: {', '.join(tool.get('networks') or []) or 'unknown'}",
                f"  Schemes: {', '.join(tool.get('schemes') or []) or 'unknown'}",
                f"  Input schema: {tool.get('has_input_schema')}",
            ]
        )
    if search.get("next_step"):
        lines.extend(["", f"Next step: {search['next_step']}"])
    return "\n".join(lines)


def _render_mcp_markdown(inspection: MCPInspection) -> str:
    payload = inspection.to_dict()
    summary = payload["summary"]
    lines = [
        "# Bazaar Doctor MCP Readiness",
        "",
        f"- Endpoint: `{payload['endpoint']}`",
        f"- Server: `{payload['server_info'].get('name', 'unknown')}`",
        f"- MCP ready: **{summary['mcp_ready']}**",
        f"- `search_resources`: {summary['has_search_resources']}",
        f"- `proxy_tool_call`: {summary['has_proxy_tool_call']}",
        f"- Search results: {summary['search_result_count']}",
        f"- Average confidence: {summary['average_confidence']}/100",
        f"- Risk counts: {_risk_counts_text(summary['risk_counts'])}",
        f"- Payment-described results: {summary['payment_described_results']}",
        f"- Search method: `{summary['search_method']}`",
        "",
        "| Tool | Risk | Confidence | Payment | Networks | Schemes | Input Schema |",
        "|------|------|-----------:|:-------:|----------|---------|:------------:|",
    ]
    for tool in payload["search"].get("tools", []):
        lines.append(
            "| "
            f"{_md_inline_code(str(tool.get('name') or ''))} | "
            f"{tool.get('risk_level')} | "
            f"{tool.get('confidence_score')} | "
            f"{tool.get('payment_required')} | "
            f"{_md_escape(', '.join(tool.get('networks') or []))} | "
            f"{_md_escape(', '.join(tool.get('schemes') or []))} | "
            f"{tool.get('has_input_schema')} |"
        )
    return "\n".join(lines)


def _render_mcp_ndjson(inspection: MCPInspection) -> str:
    payload = inspection.to_dict()
    lines = [json.dumps({"type": "mcp_summary", **payload["summary"]}, sort_keys=True)]
    for tool in payload["search"].get("tools", []):
        lines.append(json.dumps({"type": "mcp_tool", **tool}, sort_keys=True))
    return "\n".join(lines)


def _render_result(result: AuditResult, *, compact: bool = False) -> list[str]:
    probe = result.probe
    probe_text = "not probed"
    if probe:
        details = [str(probe.status)]
        if probe.http_status:
            details.insert(0, f"HTTP {probe.http_status}")
        if probe.latency_ms is not None:
            details.append(f"{probe.latency_ms}ms")
        if probe.method:
            details.append(f"via {probe.method}")
        if probe.attempts > 1:
            details.append(f"after {probe.attempts} attempts")
        probe_text = f"{probe.status} ({', '.join(details)})"

    lines = [
        "",
        f"- {result.score.total}/100 {render_grade(result.score.grade)} {result.resource.url}",
        f"  Risk: {result.risk_level} · confidence {result.confidence_score}/100",
        f"  Probe: {probe_text}",
        "  Score: "
        f"live {result.score.liveness}/30, "
        f"payment {result.score.payment}/20, "
        f"metadata {result.score.metadata}/25, "
        f"discovery {result.score.discoverability}/15, "
        f"agent {result.score.agent_readiness}/10",
    ]
    if result.issues:
        lines.append("  Issues:")
        lines.extend(f"    - {issue}" for issue in result.issues[:4])
    if result.badges:
        lines.append(f"  Badges: {', '.join(result.badges[:8])}")
    if not compact and result.recommendations:
        lines.append("  Next steps:")
        lines.extend(f"    - {recommendation}" for recommendation in result.recommendations[:4])
    if not compact and result.remediation_snippet:
        lines.extend(["  Starter Bazaar metadata snippet:", _indent(result.remediation_snippet, "    ")])
    return lines


def _indent(value: str, prefix: str) -> str:
    return "\n".join(f"{prefix}{line}" for line in value.splitlines())


def _md_inline_code(value: str) -> str:
    if not value:
        return ""
    safe = value.replace("`", "\u2018")
    return f"`{safe}`"


def _md_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _risk_counts_text(risk_counts: dict) -> str:
    return ", ".join(
        f"{key}={risk_counts.get(key, 0)}"
        for key in ("low_risk", "medium_risk", "high_risk", "not_agent_ready")
    )


__all__: Iterable[str] = (
    "render",
    "render_json",
    "render_markdown",
    "render_mcp_inspection",
    "render_ndjson",
    "render_text",
)
