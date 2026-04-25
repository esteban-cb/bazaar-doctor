from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from bazaar_doctor._logging import get_logger
from bazaar_doctor.models import AuditResult, AuditRun, BazaarResource, ProbeResult
from bazaar_doctor.probe import probe_url
from bazaar_doctor.scoring import audit_resource

ProbeFn = Callable[[str], ProbeResult]
logger = get_logger()
BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})


def run_audit(
    resources: Iterable[BazaarResource],
    *,
    source: str,
    probe: bool,
    concurrency: int = 8,
    timeout_seconds: float = 5.0,
    max_retries: int = 2,
    threshold: int | None = None,
    probe_fn: ProbeFn | None = None,
) -> AuditRun:
    """Audit ``resources`` and return a fully populated :class:`AuditRun`.

    ``probe_fn`` may be supplied to override the default probe (used in tests).
    """
    started = datetime.now(timezone.utc).isoformat()
    resource_list = list(resources)

    if not probe or not resource_list:
        results = [audit_resource(resource, None) for resource in resource_list]
        finished = datetime.now(timezone.utc).isoformat()
        return AuditRun(
            source=source,
            results=results,
            started_at=started,
            finished_at=finished,
            threshold=threshold,
        )

    def _probe(resource: BazaarResource) -> AuditResult:
        if not resource.url:
            return audit_resource(resource, None)
        if resource.http_method in BODY_METHODS:
            return audit_resource(
                resource,
                ProbeResult(
                    status="requires_request_body",
                    method=resource.http_method,
                    error="POST/PUT/PATCH resources require sample request bodies for safe probing.",
                    final_url=resource.url,
                ),
            )
        fn = probe_fn or (
            lambda url: probe_url(
                url,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
            )
        )
        try:
            probe_result = fn(resource.url)
        except Exception as error:
            logger.warning("Probe raised for %s: %s", resource.url, error)
            probe_result = ProbeResult(status="probe_error", error=str(error))
        return audit_resource(resource, probe_result)

    workers = max(1, min(concurrency, len(resource_list)))
    results: list[AuditResult] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_probe, resource): resource for resource in resource_list}
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda result: result.score.total)
    finished = datetime.now(timezone.utc).isoformat()
    return AuditRun(
        source=source,
        results=results,
        started_at=started,
        finished_at=finished,
        threshold=threshold,
    )


__all__ = ["run_audit"]
