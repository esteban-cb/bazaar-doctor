# Bazaar Doctor Agent Guide

Bazaar Doctor is a CLI for auditing x402 services in CDP Bazaar. It is safe by
default: it does not attach a wallet, sign payloads, or settle payments during
normal audits.

## Recommended Commands

Use the npm wrapper when working from this repo:

```bash
npm install
npm run doctor -- --version
npm run doctor -- scan --query "crypto news" --limit 5
npm run doctor -- mcp-search --query "crypto news" --limit 5
```

Use `npx bazaar-doctor <args>` when Bazaar Doctor is installed into another
Node project.

## Common Agent Workflows

- Use `scan` to audit semantic Bazaar search results.
- Use `catalog` to walk a paginated slice of the Bazaar catalog.
- Use `merchant` to inspect all resources for a `payTo` address.
- Use `url` to validate a single endpoint before publishing.
- Use `mcp-search` to inspect the agent-facing Bazaar MCP `search_resources`
  surface without executing paid `proxy_tool_call` requests.

## Reporting Results

When summarizing an audit, include:

- number of services audited
- average readiness score
- risk counts
- average confidence
- payment challenges observed
- unreachable services
- notable badges such as `live_payment_challenge`, `payment_required_decoded`,
  `mcp_payment_metadata`, or `settlement_verified`
- lowest-scoring services and top remediation steps

Do not invent scores, liveness results, payment requirements, or transaction
proof. Run the CLI and report what it returns.

## Verification

Before shipping changes:

```bash
python -m pytest
python -m ruff check bazaar_doctor tests
npm run doctor -- --version
npm run smoke
```

If dev tools are not installed in the managed Python runtime, run:

```bash
npm run setup:dev
```
