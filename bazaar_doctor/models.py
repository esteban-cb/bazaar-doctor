from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

JsonDict = dict[str, Any]


@dataclass(frozen=True)
class BazaarResource:
    """Normalized subset of a CDP Bazaar discovery resource."""

    url: str
    resource_type: str | None = None
    x402_version: int | None = None
    accepts: list[JsonDict] = field(default_factory=list)
    metadata: JsonDict = field(default_factory=dict)
    description: str | None = None
    http_method: str | None = None
    last_updated: str | None = None
    raw: JsonDict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: JsonDict) -> BazaarResource:
        accepts = list(raw.get("accepts") or [])
        metadata = _normalize_metadata(raw, accepts)
        return cls(
            url=str(raw.get("resource") or raw.get("url") or ""),
            resource_type=raw.get("type"),
            x402_version=_safe_int(raw.get("x402Version")),
            accepts=accepts,
            metadata=metadata,
            description=metadata.get("description") or raw.get("description"),
            http_method=_extract_http_method(metadata),
            last_updated=raw.get("lastUpdated"),
            raw=raw,
        )


@dataclass(frozen=True)
class PaymentRequirements:
    """Decoded contents of a server's PAYMENT-REQUIRED header."""

    version: int | None = None
    accepts: list[JsonDict] = field(default_factory=list)
    raw: JsonDict = field(default_factory=dict)
    header_name: str | None = None
    decode_error: str | None = None

    @property
    def present(self) -> bool:
        return self.header_name is not None and self.decode_error is None


@dataclass(frozen=True)
class ProbeResult:
    status: str
    http_status: int | None = None
    method: str | None = None
    latency_ms: int | None = None
    error: str | None = None
    payment_required: bool = False
    payment_header_present: bool = False
    payment_requirements: PaymentRequirements | None = None
    redirect_count: int = 0
    final_url: str | None = None
    attempts: int = 1


@dataclass(frozen=True)
class ScoreBreakdown:
    liveness: int
    payment: int
    metadata: int
    discoverability: int
    agent_readiness: int

    @property
    def total(self) -> int:
        return self.liveness + self.payment + self.metadata + self.discoverability + self.agent_readiness

    @property
    def grade(self) -> str:
        for threshold, label in _GRADE_THRESHOLDS:
            if self.total >= threshold:
                return label
        return "F"


_GRADE_THRESHOLDS: tuple[tuple[int, str], ...] = (
    (90, "A"),
    (80, "B"),
    (70, "C"),
    (60, "D"),
)


@dataclass(frozen=True)
class AuditResult:
    resource: BazaarResource
    score: ScoreBreakdown
    probe: ProbeResult | None
    issues: list[str]
    recommendations: list[str]
    risk_level: str = "unknown"
    confidence_score: int = 0
    badges: list[str] = field(default_factory=list)
    remediation_snippet: str | None = None

    def to_dict(self) -> JsonDict:
        data = asdict(self)
        data["score"]["total"] = self.score.total
        data["score"]["grade"] = self.score.grade
        return data


@dataclass(frozen=True)
class AuditRun:
    source: str
    results: list[AuditResult]
    started_at: str | None = None
    finished_at: str | None = None
    threshold: int | None = None

    def to_dict(self) -> JsonDict:
        scores = [result.score.total for result in self.results]
        confidences = [result.confidence_score for result in self.results]
        risk_counts = {
            risk_level: sum(1 for result in self.results if result.risk_level == risk_level)
            for risk_level in ("low_risk", "medium_risk", "high_risk", "not_agent_ready")
        }
        return {
            "source": self.source,
            "count": len(self.results),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "threshold": self.threshold,
            "summary": {
                "average_score": round(sum(scores) / len(scores), 1) if scores else 0.0,
                "average_confidence": (
                    round(sum(confidences) / len(confidences), 1) if confidences else 0.0
                ),
                "min_score": min(scores) if scores else 0,
                "max_score": max(scores) if scores else 0,
                "risk_counts": risk_counts,
                "payable": sum(
                    1 for result in self.results if result.probe and result.probe.payment_required
                ),
                "settlement_verified": sum(
                    1 for result in self.results if "settlement_verified" in result.badges
                ),
                "unreachable": sum(
                    1
                    for result in self.results
                    if result.probe and result.probe.status in {"timeout", "unreachable"}
                ),
                "below_threshold": (
                    sum(1 for score in scores if score < self.threshold)
                    if self.threshold is not None
                    else None
                ),
            },
            "results": [result.to_dict() for result in self.results],
        }


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_metadata(raw: JsonDict, accepts: list[JsonDict]) -> JsonDict:
    """Flatten CDP Bazaar discovery shapes into one metadata object.

    CDP currently surfaces discovery metadata in a few places depending on x402
    version and index path:
      - top-level ``metadata`` (documented catalog shape)
      - top-level ``description`` (semantic search shape)
      - top-level ``extensions.outputSchema`` or ``extensions.bazaar.info``
      - per-accept ``outputSchema`` and ``extensions.bazaar.info``
    """

    metadata: JsonDict = dict(raw.get("metadata") or {})
    if raw.get("description") and not metadata.get("description"):
        metadata["description"] = raw["description"]

    for candidate in _metadata_candidates(raw, accepts):
        _merge_missing(metadata, candidate)

    if not metadata.get("description"):
        for accept in accepts:
            if isinstance(accept, dict) and accept.get("description"):
                metadata["description"] = accept["description"]
                break
    return metadata


def _metadata_candidates(raw: JsonDict, accepts: list[JsonDict]) -> list[JsonDict]:
    candidates: list[JsonDict] = []
    extensions = raw.get("extensions") if isinstance(raw.get("extensions"), dict) else {}
    candidates.extend(_extract_extension_metadata(extensions))

    for accept in accepts:
        if not isinstance(accept, dict):
            continue
        if isinstance(accept.get("outputSchema"), dict):
            candidates.append(_output_schema_to_metadata(accept["outputSchema"]))
        accept_extensions = accept.get("extensions") if isinstance(accept.get("extensions"), dict) else {}
        candidates.extend(_extract_extension_metadata(accept_extensions))
    return candidates


def _extract_extension_metadata(extensions: JsonDict) -> list[JsonDict]:
    candidates: list[JsonDict] = []
    output_schema = extensions.get("outputSchema")
    if isinstance(output_schema, dict):
        candidates.append(_output_schema_to_metadata(output_schema))

    bazaar = extensions.get("bazaar")
    if isinstance(bazaar, dict):
        info = bazaar.get("info")
        if isinstance(info, dict):
            candidates.append(_output_schema_to_metadata(info))
        schema = bazaar.get("schema")
        if isinstance(schema, dict):
            candidates.append(_schema_to_metadata(schema))
    return candidates


def _output_schema_to_metadata(value: JsonDict) -> JsonDict:
    metadata: JsonDict = {}
    input_value = value.get("input")
    output_value = value.get("output")
    if isinstance(input_value, dict):
        metadata["input"] = input_value
    if isinstance(output_value, dict):
        metadata["output"] = output_value
    return metadata


def _schema_to_metadata(schema: JsonDict) -> JsonDict:
    metadata: JsonDict = {}
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return metadata
    input_schema = properties.get("input")
    output_schema = properties.get("output")
    if isinstance(input_schema, dict):
        metadata["inputSchema"] = input_schema
    if isinstance(output_schema, dict):
        metadata["outputSchema"] = output_schema
    return metadata


def _merge_missing(target: JsonDict, candidate: JsonDict) -> None:
    for key, value in candidate.items():
        if value and not target.get(key):
            target[key] = value


def _extract_http_method(metadata: JsonDict) -> str | None:
    input_value = metadata.get("input")
    if isinstance(input_value, dict) and input_value.get("method"):
        return str(input_value["method"]).upper()
    input_schema = metadata.get("inputSchema")
    if isinstance(input_schema, dict):
        method = input_schema.get("method")
        if isinstance(method, str):
            return method.upper()
    return None
