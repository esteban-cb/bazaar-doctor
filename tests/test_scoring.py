from __future__ import annotations

from bazaar_doctor.models import BazaarResource, PaymentRequirements, ProbeResult
from bazaar_doctor.scoring import audit_resource


def _full_resource() -> BazaarResource:
    return BazaarResource(
        url="https://api.example.com/weather",
        x402_version=2,
        resource_type="http",
        accepts=[
            {
                "scheme": "exact",
                "network": "eip155:8453",
                "price": "$0.01",
                "payTo": "0x0000000000000000000000000000000000000000",
            }
        ],
        metadata={
            "description": "Real-time weather conditions and forecast data for agents by city.",
            "input": {"schema": {"properties": {"city": {"type": "string"}}}},
            "output": {"example": {"temperature": 72}},
            "logo": "https://example.com/logo.svg",
        },
        last_updated="2026-04-24T00:00:00Z",
    )


def test_high_quality_payment_challenge_scores_well():
    resource = _full_resource()
    requirements = PaymentRequirements(
        version=2,
        accepts=[
            {
                "scheme": "exact",
                "network": "eip155:8453",
                "asset": "0xUSDC",
                "amount": "1000",
                "payTo": "0x1",
            }
        ],
        header_name="PAYMENT-REQUIRED",
        raw={},
    )
    probe = ProbeResult(
        status="payment_required",
        http_status=402,
        payment_required=True,
        payment_header_present=True,
        payment_requirements=requirements,
    )

    result = audit_resource(resource, probe)

    assert result.score.total >= 90
    assert result.score.grade in {"A", "B"}
    assert result.risk_level == "low_risk"
    assert result.confidence_score >= 80
    assert "live_payment_challenge" in result.badges
    assert "cdp_supported_network" in result.badges
    assert not result.remediation_snippet


def test_402_without_header_is_flagged():
    resource = _full_resource()
    probe = ProbeResult(
        status="payment_required",
        http_status=402,
        payment_required=True,
        payment_header_present=False,
    )

    result = audit_resource(resource, probe)

    assert any("PAYMENT-REQUIRED" in issue for issue in result.issues)
    assert result.score.liveness == 22
    assert result.risk_level in {"medium_risk", "high_risk"}


def test_invalid_payment_requirements_dock_score():
    resource = _full_resource()
    bad_requirements = PaymentRequirements(
        version=2,
        accepts=[{"scheme": "exact"}],
        header_name="PAYMENT-REQUIRED",
        raw={},
    )
    probe = ProbeResult(
        status="payment_required",
        http_status=402,
        payment_required=True,
        payment_header_present=True,
        payment_requirements=bad_requirements,
    )

    result = audit_resource(resource, probe)

    assert any("PAYMENT-REQUIRED accepts[0]" in issue for issue in result.issues)
    assert result.score.liveness < 30


def test_templated_url_is_not_marked_dead():
    resource = BazaarResource(
        url="https://api.example.com/news/type/:type",
        accepts=[{"scheme": "exact", "network": "eip155:8453", "price": "$0.01", "payTo": "0x0"}],
    )

    result = audit_resource(resource, ProbeResult(status="templated_url"))

    assert result.score.liveness == 12
    assert any("template parameters" in issue for issue in result.issues)


def test_missing_metadata_generates_remediation_snippet():
    resource = BazaarResource(
        url="https://api.example.com/paid",
        accepts=[{"scheme": "exact", "network": "solana", "amount": "1000"}],
    )

    result = audit_resource(resource, ProbeResult(status="unreachable", error="timeout"))

    assert result.score.total < 50
    assert result.risk_level == "not_agent_ready"
    assert result.confidence_score < 50
    assert result.remediation_snippet is not None
    assert "declareDiscoveryExtension" in result.remediation_snippet
    assert any("No Bazaar metadata" in issue for issue in result.issues)


def test_network_disagreement_is_flagged():
    resource = _full_resource()
    requirements = PaymentRequirements(
        version=2,
        accepts=[
            {
                "scheme": "exact",
                "network": "eip155:8453",
                "asset": "0xUSDC",
                "amount": "1000",
                "payTo": "0x1",
            }
        ],
        header_name="PAYMENT-REQUIRED",
        raw={},
    )
    resource_with_solana = BazaarResource(
        url=resource.url,
        x402_version=2,
        resource_type="http",
        accepts=[
            {
                "scheme": "exact",
                "network": "solana",
                "price": "$0.01",
                "payTo": "0x0",
            }
        ],
        metadata=resource.metadata,
        last_updated=resource.last_updated,
    )
    probe = ProbeResult(
        status="payment_required",
        http_status=402,
        payment_required=True,
        payment_header_present=True,
        payment_requirements=requirements,
    )

    result = audit_resource(resource_with_solana, probe)

    assert any("disagree about supported networks" in issue for issue in result.issues)


def test_usdc_asset_address_is_priced_without_symbol_name():
    resource = BazaarResource(
        url="https://api.example.com/weather",
        accepts=[
            {
                "scheme": "exact",
                "network": "base",
                "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                "maxAmountRequired": "2000",
                "payTo": "0xabc",
            }
        ],
        metadata={
            "description": "Real-time weather conditions and forecast data for agents by city.",
            "input": {"method": "GET", "type": "http"},
            "output": {"example": {"temperature": 72}},
        },
        resource_type="http",
        x402_version=2,
        last_updated="2026-04-24T00:00:00Z",
    )

    result = audit_resource(resource, ProbeResult(status="payment_required", payment_required=True))

    assert result.score.agent_readiness >= 7
    assert "low_cost" in result.badges


def test_cdp_supported_non_base_network_scores_as_agent_ready():
    resource = BazaarResource(
        url="https://api.example.com/world-data",
        accepts=[
            {
                "scheme": "exact",
                "network": "eip155:480",
                "asset": "0x79A02482A880bCE3F13e09Da970dC34db4CD24d1",
                "amount": "2000",
                "payTo": "0xabc",
            }
        ],
        metadata={
            "description": "World-chain data service for agents that need paid structured responses.",
            "input": {"method": "GET", "type": "http"},
            "output": {"example": {"ok": True}},
        },
        resource_type="http",
        x402_version=2,
        last_updated="2026-04-24T00:00:00Z",
    )

    result = audit_resource(resource, ProbeResult(status="payment_required", payment_required=True))

    assert result.score.payment == 20
    assert result.score.agent_readiness >= 7
    assert not any("Base or Base Sepolia" in recommendation for recommendation in result.recommendations)
    assert "cdp_supported_network" in result.badges


def test_upto_scheme_is_treated_as_cdp_supported():
    resource = BazaarResource(
        url="https://api.example.com/usage-priced",
        accepts=[
            {
                "scheme": "upto",
                "network": "eip155:8453",
                "maxUsdPrice": "0.03",
                "payTo": "0xabc",
            }
        ],
        metadata={
            "description": "Usage-priced API for agents with an upper payment bound.",
            "input": {"method": "GET", "type": "http"},
            "output": {"example": {"units": 1}},
        },
        resource_type="http",
        x402_version=2,
        last_updated="2026-04-24T00:00:00Z",
    )

    result = audit_resource(resource, ProbeResult(status="payment_required", payment_required=True))

    assert result.score.payment == 20
    assert not any("scheme is supported" in recommendation for recommendation in result.recommendations)
    assert "cdp_supported_scheme" in result.badges


def test_settlement_verified_badge_from_metadata():
    resource = _full_resource()
    resource = BazaarResource(
        url=resource.url,
        x402_version=resource.x402_version,
        resource_type=resource.resource_type,
        accepts=resource.accepts,
        metadata={**resource.metadata, "verification": {"settlementVerified": True}},
        last_updated=resource.last_updated,
    )

    result = audit_resource(resource, ProbeResult(status="payment_required", payment_required=True))

    assert "settlement_verified" in result.badges


def test_structured_bazaar_extension_metadata_is_not_flagged_missing():
    resource = BazaarResource.from_dict(
        {
            "resource": "https://api.example.com/weather",
            "type": "http",
            "x402Version": 2,
            "description": "Weather forecast for any location via Open-Meteo",
            "lastUpdated": "2026-04-24T00:00:00Z",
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
                                "input": {"method": "GET", "type": "http", "queryParams": {}},
                                "output": {"type": "json", "example": {"temperature": 72}},
                            }
                        }
                    },
                }
            ],
        }
    )

    result = audit_resource(resource, None)

    assert not any("No structured Bazaar metadata" in issue for issue in result.issues)
    assert not any("Missing input schema" in issue for issue in result.issues)
    assert not any("Missing output schema" in issue for issue in result.issues)
