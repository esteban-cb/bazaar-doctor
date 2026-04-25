from __future__ import annotations

from bazaar_doctor.models import BazaarResource, ProbeResult
from bazaar_doctor.runner import run_audit


def test_run_audit_concurrent_probes_run_for_each_resource():
    resources = [BazaarResource(url=f"https://example.com/{i}") for i in range(5)]
    seen: list[str] = []

    def probe(url: str) -> ProbeResult:
        seen.append(url)
        return ProbeResult(
            status="payment_required",
            http_status=402,
            payment_required=True,
            payment_header_present=True,
        )

    run = run_audit(
        resources,
        source="test",
        probe=True,
        concurrency=4,
        probe_fn=probe,
        threshold=60,
    )

    assert sorted(seen) == sorted(resource.url for resource in resources)
    assert len(run.results) == 5
    assert run.threshold == 60


def test_run_audit_reports_probe_exceptions_as_probe_error():
    def probe(_url: str) -> ProbeResult:
        raise RuntimeError("boom")

    run = run_audit(
        [BazaarResource(url="https://example.com/1")],
        source="test",
        probe=True,
        concurrency=1,
        probe_fn=probe,
    )

    assert run.results[0].probe is not None
    assert run.results[0].probe.status == "probe_error"


def test_run_audit_skips_probes_when_disabled():
    calls: list[str] = []

    def probe(url: str) -> ProbeResult:
        calls.append(url)
        return ProbeResult(status="alive")

    run_audit(
        [BazaarResource(url="https://example.com/1")],
        source="test",
        probe=False,
        probe_fn=probe,
    )

    assert calls == []


def test_run_audit_does_not_probe_post_without_body():
    resource = BazaarResource(
        url="https://example.com/post",
        metadata={"input": {"method": "POST", "bodyType": "json"}},
        http_method="POST",
    )
    calls: list[str] = []

    def probe(url: str) -> ProbeResult:
        calls.append(url)
        return ProbeResult(status="alive")

    run = run_audit([resource], source="test", probe=True, probe_fn=probe)

    assert calls == []
    assert run.results[0].probe is not None
    assert run.results[0].probe.status == "requires_request_body"
