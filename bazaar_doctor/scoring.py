from __future__ import annotations

from urllib.parse import urlparse

from bazaar_doctor.headers import validate_payment_requirements
from bazaar_doctor.models import (
    AuditResult,
    BazaarResource,
    PaymentRequirements,
    ProbeResult,
    ScoreBreakdown,
)

CDP_SUPPORTED_NETWORK_IDS = frozenset(
    {
        "base",
        "base-sepolia",
        "eip155:8453",
        "eip155:84532",
        "polygon",
        "eip155:137",
        "arbitrum",
        "arbitrum-one",
        "eip155:42161",
        "world",
        "eip155:480",
        "world-sepolia",
        "eip155:4801",
        "solana",
        "solana-mainnet",
        "solana-devnet",
        "solana:5eykt4usfv8p8njdtrepy1vzqkqzkvdp",
        "solana:etwtrabzayq6imfeykouru166vu2xqa1",
    }
)
CDP_SUPPORTED_SCHEMES = frozenset({"exact", "upto"})
LOW_COST_MICROPAYMENT_CEILING_USD = 0.05
USDC_DECIMALS = 1_000_000
KNOWN_STABLECOIN_ASSETS = frozenset(
    {
        "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "0x036cbd53842c5426634e7929541ec2318f3dcf7e",
        "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359",
        "0xaf88d065e77cc2239327c5edb3a432268e5831",
        "0x79a02482a880bce3f13e09da970dc34db4cd24d1",
        "epjfwdd5aufqssqem2qn1xzybapc8g4weggkzwytdt1v",
        "4zmmc9srt5ri5x14gagxhahii3gnpaeerypjgzjdncdu",
    }
)
MAX_SCORE = 100
METHOD_NOT_ALLOWED_STATUS = 405
PAYMENT_FULL_SCORE = 20
DESCRIPTION_FULL_LENGTH = 40
X402_V2_VERSION = 2
MIN_AGENT_READY_SCORE = 4
HIGH_RISK_SCORE_THRESHOLD = 75
HIGH_RISK_CONFIDENCE_THRESHOLD = 60
MEDIUM_RISK_SCORE_THRESHOLD = 90
MEDIUM_RISK_CONFIDENCE_THRESHOLD = 80


def audit_resource(resource: BazaarResource, probe: ProbeResult | None = None) -> AuditResult:
    issues: list[str] = []
    recommendations: list[str] = []

    liveness = _score_liveness(probe, issues, recommendations)
    payment = _score_payment(resource, probe, issues, recommendations)
    metadata = _score_metadata(resource, issues, recommendations)
    discoverability = _score_discoverability(resource, issues, recommendations)
    agent_readiness = _score_agent_readiness(resource, probe, issues, recommendations)
    score = ScoreBreakdown(
        liveness=liveness,
        payment=payment,
        metadata=metadata,
        discoverability=discoverability,
        agent_readiness=agent_readiness,
    )
    badges = _verification_badges(resource, probe)
    confidence_score = _confidence_score(resource, probe, issues)
    risk_level = _risk_level(score, confidence_score, resource, probe)

    snippet = _remediation_snippet(resource) if _needs_snippet(resource) else None

    return AuditResult(
        resource=resource,
        score=score,
        probe=probe,
        issues=issues,
        recommendations=recommendations,
        risk_level=risk_level,
        confidence_score=confidence_score,
        badges=badges,
        remediation_snippet=snippet,
    )


def _score_liveness(
    probe: ProbeResult | None,
    issues: list[str],
    recommendations: list[str],
) -> int:
    if probe is None:
        recommendations.append("Run with liveness probing enabled before curating or ranking this service.")
        return 10
    if probe.payment_required:
        if not probe.payment_header_present:
            issues.append("Endpoint returned 402 but did not include a PAYMENT-REQUIRED header.")
            recommendations.append("Return x402 payment requirements in the PAYMENT-REQUIRED header.")
            return 22
        score = 30
        requirements_issues, requirements_recommendations = validate_payment_requirements(
            probe.payment_requirements
        )
        for issue in requirements_issues:
            issues.append(issue)
            score -= 2
        for recommendation in requirements_recommendations:
            recommendations.append(recommendation)
        return max(score, 18)
    if probe.status == "templated_url":
        issues.append("Resource URL contains template parameters and cannot be safely probed literally.")
        recommendations.append(
            "Add Bazaar input examples or resolve the template before running liveness checks."
        )
        return 12
    if probe.status == "requires_request_body":
        issues.append("Resource requires a request body and was not probed to avoid unsafe side effects.")
        recommendations.append(
            "Provide a sample request body before running a POST/PUT/PATCH liveness check."
        )
        return 12
    if probe.status == "alive":
        if probe.http_status in {401, 403}:
            issues.append("Endpoint is reachable but appears auth-gated before payment.")
            recommendations.append(
                "Make the x402 payment challenge reachable before API-key or session auth."
            )
            return 14
        if probe.http_status == METHOD_NOT_ALLOWED_STATUS:
            issues.append("Endpoint rejected an unauthenticated GET probe.")
            recommendations.append(
                "Declare HTTP method and input examples so buyers can inspect requirements before paying."
            )
            return 10
        issues.append(f"Endpoint returned HTTP {probe.http_status} instead of a 402 payment challenge.")
        recommendations.append("Verify the advertised resource URL points at the x402-protected route.")
        return 16
    if probe.status in {"timeout", "unreachable"}:
        issues.append(f"Endpoint is not reachable during probe: {probe.error or probe.status}.")
        recommendations.append(
            "Remove dead endpoints from Bazaar or restore the backing service before promotion."
        )
        return 0
    if probe.status == "invalid_url":
        issues.append(f"Resource URL is invalid: {probe.error}.")
        return 0
    issues.append(f"Endpoint probe returned {probe.status}.")
    recommendations.append(
        "Confirm the route is live and emits x402 payment requirements without manual setup."
    )
    return 4


def _score_payment(
    resource: BazaarResource,
    probe: ProbeResult | None,
    issues: list[str],
    recommendations: list[str],
) -> int:
    accepts = list(resource.accepts)
    if probe and probe.payment_requirements and probe.payment_requirements.accepts:
        accepts = list(probe.payment_requirements.accepts) or accepts
    if not accepts:
        issues.append("No accepted payment requirements are advertised.")
        recommendations.append(
            "Declare at least one `accepts` entry with scheme, network, asset, price, and payTo."
        )
        return 0

    score = 5
    if any(_has_value(accept, "scheme") for accept in accepts):
        score += 4
    else:
        issues.append("Payment requirements are missing `scheme`.")

    if any(_has_value(accept, "payTo") for accept in accepts):
        score += 4
    else:
        issues.append("Payment requirements are missing `payTo`.")

    if any(_has_price(accept) for accept in accepts):
        score += 4
    else:
        issues.append("Payment requirements are missing price or amount.")

    schemes = {_string_value(accept, "scheme") for accept in accepts}
    if schemes and not schemes & CDP_SUPPORTED_SCHEMES:
        recommendations.append(
            "Confirm this scheme is supported by the buyer wallet and facilitator you expect agents to use."
        )

    networks = {_network_value(accept) for accept in accepts}
    if networks & CDP_SUPPORTED_NETWORK_IDS:
        score += 3
    else:
        recommendations.append(
            "Advertise at least one CDP-supported network such as Base, Polygon, Arbitrum, World, or Solana."
        )

    bazaar_networks = {_network_value(accept) for accept in resource.accepts}
    if probe and probe.payment_requirements and probe.payment_requirements.accepts:
        live_networks = {_network_value(accept) for accept in probe.payment_requirements.accepts}
        if bazaar_networks and live_networks and bazaar_networks.isdisjoint(live_networks):
            issues.append("Bazaar metadata and live PAYMENT-REQUIRED disagree about supported networks.")

    if score < PAYMENT_FULL_SCORE:
        recommendations.append(
            "Use the CDP Facilitator and x402 v2 payment requirements for production readiness."
        )
    return min(score, PAYMENT_FULL_SCORE)


def _score_metadata(
    resource: BazaarResource,
    issues: list[str],
    recommendations: list[str],
) -> int:
    metadata = resource.metadata
    score = 0
    description = str(metadata.get("description") or resource.raw.get("description") or "")
    if not metadata and not description:
        issues.append("No Bazaar metadata is present.")
        recommendations.append(
            "Attach a Bazaar discovery extension with description, input schema, and output example."
        )
        return 0
    if not metadata:
        issues.append("No structured Bazaar metadata is present.")
        recommendations.append("Attach a Bazaar discovery extension with input schema and output example.")

    if len(description.strip()) >= DESCRIPTION_FULL_LENGTH:
        score += 7
    elif description:
        score += 3
        recommendations.append("Expand the description so semantic search understands the service use case.")
    else:
        issues.append("Missing semantic description.")

    if _has_schema(metadata, "input") or _has_schema(metadata, "inputSchema"):
        score += 6
    else:
        issues.append("Missing input schema.")

    if _has_schema(metadata, "output") or _has_schema(metadata, "outputSchema"):
        score += 6
    else:
        issues.append("Missing output schema or example.")

    if metadata.get("logo") or metadata.get("favicon") or metadata.get("icon"):
        score += 3
    else:
        recommendations.append("Add logo or favicon metadata once Bazaar supports service-provided artwork.")

    if resource.x402_version and resource.x402_version >= X402_V2_VERSION:
        score += 3
    else:
        recommendations.append("Prefer x402 v2 discovery metadata for stricter schema validation.")

    return min(score, 25)


def _score_discoverability(
    resource: BazaarResource,
    issues: list[str],
    recommendations: list[str],
) -> int:
    score = 0
    parsed = urlparse(resource.url)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        score += 5
    else:
        issues.append("Resource URL is missing or invalid.")

    if resource.last_updated:
        score += 3
    else:
        recommendations.append(
            "Complete a successful CDP settle so Bazaar refreshes lastUpdated/index state."
        )

    if resource.resource_type == "http":
        score += 2

    if resource.metadata:
        score += 3

    if resource.accepts:
        score += 2

    return min(score, 15)


def _score_agent_readiness(
    resource: BazaarResource,
    probe: ProbeResult | None,
    issues: list[str],
    recommendations: list[str],
) -> int:
    score = 0
    accepts = _effective_accepts(resource, probe)
    prices = [_price_usd(accept) for accept in accepts]
    known_prices = [price for price in prices if price is not None]
    if known_prices and min(known_prices) <= LOW_COST_MICROPAYMENT_CEILING_USD:
        score += 3
    elif known_prices:
        recommendations.append("Consider a low-cost test route so agents can evaluate the service cheaply.")
    elif any(_has_price(accept) for accept in accepts):
        score += 1
        recommendations.append(
            "Expose USD-denominated price metadata if you want agents to estimate affordability."
        )
    else:
        recommendations.append("Expose machine-readable price data so agents can reason about spend.")

    if _has_schema(resource.metadata, "input") or _has_schema(resource.metadata, "inputSchema"):
        score += 3
    else:
        issues.append("Agents lack enough input schema to call this service reliably.")

    if _has_schema(resource.metadata, "output") or _has_schema(resource.metadata, "outputSchema"):
        score += 2

    if any(_network_value(accept) in CDP_SUPPORTED_NETWORK_IDS for accept in accepts):
        score += 2

    return min(score, 10)


def _risk_level(
    score: ScoreBreakdown,
    confidence_score: int,
    resource: BazaarResource,
    probe: ProbeResult | None,
) -> str:
    accepts = _effective_accepts(resource, probe)
    if (
        score.liveness == 0
        or score.payment == 0
        or score.agent_readiness < MIN_AGENT_READY_SCORE
        or not accepts
        or (probe and probe.status in {"invalid_url", "timeout", "unreachable"})
    ):
        return "not_agent_ready"
    if score.total < HIGH_RISK_SCORE_THRESHOLD or confidence_score < HIGH_RISK_CONFIDENCE_THRESHOLD:
        return "high_risk"
    if (
        score.total < MEDIUM_RISK_SCORE_THRESHOLD
        or confidence_score < MEDIUM_RISK_CONFIDENCE_THRESHOLD
        or bool(_missing_schema_count(resource))
    ):
        return "medium_risk"
    return "low_risk"


def _confidence_score(
    resource: BazaarResource,
    probe: ProbeResult | None,
    issues: list[str],
) -> int:
    confidence = 100
    if probe is None:
        confidence -= 35
    elif probe.status in {"templated_url", "requires_request_body"}:
        confidence -= 25
    elif probe.status in {"timeout", "unreachable", "invalid_url"}:
        confidence -= 60
    elif not probe.payment_required:
        confidence -= 25
    elif not probe.payment_header_present:
        confidence -= 30

    if probe and probe.payment_requirements and probe.payment_requirements.decode_error:
        confidence -= 25
    if probe and probe.attempts > 1:
        confidence -= min(15, 5 * (probe.attempts - 1))
    if not resource.metadata:
        confidence -= 20
    confidence -= 10 * _missing_schema_count(resource)
    if not resource.last_updated:
        confidence -= 5
    if not _effective_accepts(resource, probe):
        confidence -= 20
    if any("disagree" in issue for issue in issues):
        confidence -= 10
    return max(0, min(100, confidence))


def _missing_schema_count(resource: BazaarResource) -> int:
    missing = 0
    if not (_has_schema(resource.metadata, "input") or _has_schema(resource.metadata, "inputSchema")):
        missing += 1
    if not (_has_schema(resource.metadata, "output") or _has_schema(resource.metadata, "outputSchema")):
        missing += 1
    return missing


def _verification_badges(resource: BazaarResource, probe: ProbeResult | None) -> list[str]:
    badges = ["read_only_audit"]
    accepts = _effective_accepts(resource, probe)
    if probe and probe.payment_required:
        badges.append("live_payment_challenge")
    if probe and probe.payment_header_present and not (
        probe.payment_requirements and probe.payment_requirements.decode_error
    ):
        badges.append("payment_required_decoded")
    if _x402_version(resource, probe) >= X402_V2_VERSION:
        badges.append("x402_v2")
    if any(_network_value(accept) in CDP_SUPPORTED_NETWORK_IDS for accept in accepts):
        badges.append("cdp_supported_network")
    if any(_string_value(accept, "scheme") in CDP_SUPPORTED_SCHEMES for accept in accepts):
        badges.append("cdp_supported_scheme")
    has_low_cost = any(
        (price := _price_usd(accept)) is not None and price <= LOW_COST_MICROPAYMENT_CEILING_USD
        for accept in accepts
    )
    if has_low_cost:
        badges.append("low_cost")
    if _has_schema(resource.metadata, "input") or _has_schema(resource.metadata, "inputSchema"):
        badges.append("structured_input")
    if _has_schema(resource.metadata, "output") or _has_schema(resource.metadata, "outputSchema"):
        badges.append("structured_output")
    if resource.last_updated:
        badges.append("indexed_in_bazaar")
    if _settlement_verified(resource):
        badges.append("settlement_verified")
    return badges


def _x402_version(resource: BazaarResource, probe: ProbeResult | None) -> int:
    if probe and probe.payment_requirements and probe.payment_requirements.version:
        return probe.payment_requirements.version
    return resource.x402_version or 0


def _settlement_verified(resource: BazaarResource) -> bool:
    verification = resource.metadata.get("verification")
    return bool(
        resource.raw.get("settlementVerified")
        or resource.raw.get("settlement_verified")
        or resource.metadata.get("settlementVerified")
        or resource.metadata.get("settlement_verified")
        or (isinstance(verification, dict) and verification.get("settlementVerified"))
    )


def _needs_snippet(resource: BazaarResource) -> bool:
    return (
        not resource.metadata
        or not (_has_schema(resource.metadata, "input") or _has_schema(resource.metadata, "inputSchema"))
        or not (_has_schema(resource.metadata, "output") or _has_schema(resource.metadata, "outputSchema"))
    )


def _remediation_snippet(resource: BazaarResource) -> str:
    description = (
        resource.metadata.get("description")
        or resource.raw.get("description")
        or "Describe the job this paid API performs for an AI agent."
    )
    return f"""// Register bazaarResourceServerExtension on the x402 resource server,
// point verify/settle at the CDP Facilitator, and inspect EXTENSION-RESPONSES.
declareDiscoveryExtension({{
  input: {{ query: "example request" }},
  inputSchema: {{
    properties: {{
      query: {{
        type: "string",
        description: "What the buyer wants this service to process",
      }},
    }},
    required: ["query"],
  }},
  output: {{
    example: {{ result: "example response" }},
    schema: {{
      properties: {{
        result: {{ type: "string" }},
      }},
      required: ["result"],
    }},
  }},
  description: {description!r},
}})"""


def _has_schema(metadata: dict, key: str) -> bool:
    value = metadata.get(key)
    if isinstance(value, dict):
        return bool(
            value.get("schema")
            or value.get("properties")
            or value.get("example")
            or value.get("method")
            or value.get("queryParams")
            or value.get("body")
            or value.get("type")
        )
    return bool(value)


def _has_value(data: dict, key: str) -> bool:
    return bool(data.get(key))


def _string_value(data: dict, key: str) -> str:
    value = data.get(key)
    return str(value).lower() if value is not None else ""


def _network_value(accept: dict) -> str:
    return _string_value(accept, "network")


def _has_price(accept: dict) -> bool:
    return any(
        accept.get(key) is not None
        for key in ("price", "amount", "maxAmountRequired", "maxUsdPrice", "usdPrice")
    )


def _price_usd(accept: dict) -> float | None:
    for key in ("price", "usdPrice", "maxUsdPrice"):
        value = accept.get(key)
        if value is None:
            continue
        text = str(value).strip().replace("$", "")
        try:
            return float(text)
        except ValueError:
            continue
    amount = accept.get("amount")
    asset = str(accept.get("asset") or "").lower()
    extra = accept.get("extra") if isinstance(accept.get("extra"), dict) else {}
    asset_name = str(extra.get("name") or "").lower()
    if amount is None:
        amount = accept.get("maxAmountRequired")
    if amount is None or not _is_stablecoin_like(asset, asset_name):
        return None
    try:
        return float(amount) / USDC_DECIMALS
    except (TypeError, ValueError):
        return None


def _is_stablecoin_like(asset: str, asset_name: str) -> bool:
    return (
        asset in KNOWN_STABLECOIN_ASSETS
        or "usdc" in asset
        or "usd coin" in asset_name
        or "usdc" in asset_name
        or "usdt" in asset_name
        or "eurc" in asset_name
    )


def _effective_accepts(resource: BazaarResource, probe: ProbeResult | None) -> list[dict]:
    if probe and probe.payment_requirements and probe.payment_requirements.accepts:
        return list(probe.payment_requirements.accepts)
    return list(resource.accepts)


__all__ = ["MAX_SCORE", "PaymentRequirements", "audit_resource"]
