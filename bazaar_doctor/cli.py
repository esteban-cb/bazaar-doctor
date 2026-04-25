from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import datetime

from bazaar_doctor import __version__
from bazaar_doctor._logging import configure_logging, get_logger
from bazaar_doctor._ui import Spinner, animate_count_up, print_banner, print_credit, print_done
from bazaar_doctor.client import (
    DEFAULT_DISCOVERY_BASE_URL,
    BazaarClient,
    BazaarClientError,
)
from bazaar_doctor.mcp import DEFAULT_MCP_URL, BazaarMCPClient, BazaarMCPError
from bazaar_doctor.models import AuditRun, BazaarResource
from bazaar_doctor.report import render, render_mcp_inspection
from bazaar_doctor.runner import run_audit

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_THRESHOLD_BREACH = 2

OUTPUT_FORMATS = ("text", "json", "ndjson", "markdown")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    configure_logging(verbosity=args.verbose, quiet=args.quiet)
    logger = get_logger()

    if args.command == "mcp-search":
        if args.output == "text":
            print_banner()
        try:
            inspection = _handle_mcp_search(args)
        except BazaarMCPError as error:
            logger.error("Bazaar MCP request failed: %s", error)
            return EXIT_RUNTIME_ERROR
        print(render_mcp_inspection(inspection, args.output))
        if args.output == "text":
            print_done("MCP readiness inspection complete")
            print_credit()
        return EXIT_OK

    handler: Callable[[argparse.Namespace], AuditRun] | None = {
        "scan": _handle_scan,
        "catalog": _handle_catalog,
        "merchant": _handle_merchant,
        "url": _handle_url,
    }.get(args.command)

    if handler is None:
        parser.print_help()
        return EXIT_RUNTIME_ERROR

    if args.output == "text":
        print_banner()

    try:
        run = handler(args)
    except BazaarClientError as error:
        logger.error("CDP Bazaar request failed: %s", error)
        return EXIT_RUNTIME_ERROR
    except (ValueError, json.JSONDecodeError) as error:
        logger.error("Invalid input: %s", error)
        return EXIT_RUNTIME_ERROR
    except KeyboardInterrupt:
        logger.error("Interrupted by user")
        return EXIT_RUNTIME_ERROR

    if args.output == "text":
        animate_count_up("Services audited", target_value=len(run.results))

    print(render(run, args.output))

    if args.output == "text":
        summary = run.to_dict()["summary"]
        duration_ms = _duration_ms(run)
        print_done(
            f"Audited {len(run.results)} services in {duration_ms} ms · "
            f"average score {summary['average_score']}/100"
        )
        print_credit()

    if args.fail_under is not None and any(result.score.total < args.fail_under for result in run.results):
        logger.warning(
            "%s service(s) scored below threshold %s",
            sum(1 for result in run.results if result.score.total < args.fail_under),
            args.fail_under,
        )
        return EXIT_THRESHOLD_BREACH

    return EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bazaar-doctor",
        description=(
            "Audit x402 Bazaar services for liveness, x402 protocol compliance, "
            "discoverability, and agent readiness."
        ),
    )
    parser.add_argument("--version", action="version", version=f"bazaar-doctor {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    _add_common_flags(_register_scan(subparsers))
    _add_common_flags(_register_catalog(subparsers))
    _add_common_flags(_register_merchant(subparsers))
    _add_common_flags(_register_url(subparsers))
    _register_mcp_search(subparsers)

    return parser


def _register_scan(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "scan",
        help="Audit services from CDP Bazaar semantic search.",
        description="Run a Bazaar semantic search and audit each returned service.",
    )
    parser.add_argument("--query", help="Semantic search query.")
    parser.add_argument("--limit", type=int, default=10, help="Number of services to audit (max 20).")
    parser.add_argument("--network", help="Filter by network, e.g. eip155:8453.")
    parser.add_argument("--scheme", help="Filter by payment scheme, e.g. exact.")
    parser.add_argument("--asset", help="Filter by asset, e.g. usdc.")
    parser.add_argument("--pay-to", help="Filter by recipient wallet address.")
    parser.add_argument("--max-usd-price", help="Filter by max USD price (e.g. 0.05).")
    parser.add_argument(
        "--extension",
        action="append",
        dest="extensions",
        help="Match services that advertise a Bazaar extension. Repeatable.",
    )
    return parser


def _register_catalog(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "catalog",
        help="Audit services from the paginated CDP Bazaar catalog.",
        description="Walk the CDP Bazaar paginated catalog and audit each indexed resource.",
    )
    parser.add_argument("--limit", type=int, default=50, help="Maximum services to audit overall.")
    parser.add_argument("--page-size", type=int, default=100, help="Items per page (max 1000).")
    parser.add_argument("--type", dest="type_filter", help="Filter by resource type, e.g. http.")
    return parser


def _register_merchant(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "merchant",
        help="Audit all Bazaar resources for a single payTo address.",
        description="Look up the Bazaar resources registered to a merchant payTo address.",
    )
    parser.add_argument("pay_to", help="Merchant payTo address (EVM 0x... or Solana base58).")
    parser.add_argument("--limit", type=int, default=25, help="Page size (max 100 per request).")
    parser.add_argument("--offset", type=int, default=0, help="Pagination offset.")
    return parser


def _register_url(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "url",
        help="Audit a single resource URL without querying Bazaar.",
        description=("Useful for sellers validating an x402 endpoint before publishing it to Bazaar."),
    )
    parser.add_argument("resource_url")
    parser.add_argument("--metadata-json", help="Optional Bazaar metadata JSON object.")
    return parser


def _register_mcp_search(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "mcp-search",
        help="Inspect the agent-facing Bazaar MCP search_resources surface.",
        description=(
            "Safely connect to the Bazaar MCP endpoint, verify built-in tools, "
            "and inspect search_resources results without making paid proxy calls."
        ),
    )
    parser.add_argument("--query", help="Free-text search query.")
    parser.add_argument("--limit", type=int, default=5, help="Number of MCP search results to inspect.")
    parser.add_argument("--network", help="Filter by network, e.g. eip155:8453.")
    parser.add_argument("--scheme", help="Filter by payment scheme, e.g. exact or upto.")
    parser.add_argument("--asset", help="Filter by asset address.")
    parser.add_argument("--pay-to", help="Filter by recipient wallet address.")
    parser.add_argument("--max-usd-price", help="Filter by max USD price.")
    parser.add_argument(
        "--extension",
        action="append",
        dest="extensions",
        help="Match tools that advertise a Bazaar extension. Repeatable.",
    )
    parser.add_argument("--mcp-url", default=DEFAULT_MCP_URL, help="Bazaar MCP endpoint URL.")
    parser.add_argument("--output", choices=OUTPUT_FORMATS, default="text")
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds.")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="Increase logging.")
    parser.add_argument("--quiet", action="store_true", help="Suppress logging.")
    return parser


def _add_common_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output", choices=OUTPUT_FORMATS, default="text")
    parser.add_argument("--no-probe", action="store_true", help="Skip endpoint liveness probes.")
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds.")
    parser.add_argument("--max-retries", type=int, default=2, help="Retries per HTTP call.")
    parser.add_argument("--concurrency", type=int, default=8, help="Concurrent probe workers.")
    parser.add_argument("--discovery-base-url", default=DEFAULT_DISCOVERY_BASE_URL)
    parser.add_argument(
        "--fail-under",
        type=int,
        help="Exit with code 2 if any service scores below this threshold.",
    )
    parser.add_argument("-v", "--verbose", action="count", default=0, help="Increase logging.")
    parser.add_argument("--quiet", action="store_true", help="Suppress logging.")


def _handle_scan(args: argparse.Namespace) -> AuditRun:
    client = _client_from_args(args)
    resources = client.search(
        args.query,
        limit=args.limit,
        network=args.network,
        scheme=args.scheme,
        asset=args.asset,
        pay_to=args.pay_to,
        max_usd_price=args.max_usd_price,
        extensions=args.extensions,
    )
    source = f"{args.discovery_base_url}/search query={args.query!r}"
    return _run(args, resources, source)


def _handle_catalog(args: argparse.Namespace) -> AuditRun:
    client = _client_from_args(args)
    resources = list(
        client.iter_catalog(
            page_size=args.page_size,
            max_resources=args.limit,
            type_filter=args.type_filter,
        )
    )
    source = f"{args.discovery_base_url}/resources max={args.limit} page_size={args.page_size}"
    return _run(args, resources, source)


def _handle_merchant(args: argparse.Namespace) -> AuditRun:
    client = _client_from_args(args)
    resources = client.merchant(args.pay_to, limit=args.limit, offset=args.offset)
    source = f"{args.discovery_base_url}/merchant payTo={args.pay_to}"
    return _run(args, resources, source)


def _handle_url(args: argparse.Namespace) -> AuditRun:
    metadata = json.loads(args.metadata_json) if args.metadata_json else {}
    resource = BazaarResource(url=args.resource_url, metadata=metadata)
    return _run(args, [resource], source=f"single-url {args.resource_url}")


def _handle_mcp_search(args: argparse.Namespace):
    client = BazaarMCPClient(args.mcp_url, timeout_seconds=args.timeout)
    return client.inspect_search(
        query=args.query,
        limit=args.limit,
        network=args.network,
        scheme=args.scheme,
        asset=args.asset,
        pay_to=args.pay_to,
        max_usd_price=args.max_usd_price,
        extensions=args.extensions,
    )


def _client_from_args(args: argparse.Namespace) -> BazaarClient:
    return BazaarClient(
        args.discovery_base_url,
        timeout_seconds=args.timeout,
        max_retries=args.max_retries,
    )


def _run(args: argparse.Namespace, resources, source: str) -> AuditRun:
    spinner_message = (
        f"Auditing {len(resources)} service(s) (concurrency={args.concurrency})…"
        if not args.no_probe
        else f"Scoring {len(resources)} service(s) (no live probes)…"
    )
    with Spinner(spinner_message, active=args.output == "text" and not args.quiet):
        return run_audit(
            resources,
            source=source,
            probe=not args.no_probe,
            concurrency=args.concurrency,
            timeout_seconds=args.timeout,
            max_retries=args.max_retries,
            threshold=args.fail_under,
        )


def _duration_ms(run: AuditRun) -> int:
    if not run.started_at or not run.finished_at:
        return 0
    started = datetime.fromisoformat(run.started_at)
    finished = datetime.fromisoformat(run.finished_at)
    return int((finished - started).total_seconds() * 1000)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
