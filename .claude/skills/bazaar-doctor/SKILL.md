---
name: bazaar-doctor
description: Audit x402 Bazaar services for liveness, PAYMENT-REQUIRED quality, discovery metadata, risk, confidence, verification badges, and agent readiness using the Bazaar Doctor CLI. Use when evaluating Bazaar services, validating a merchant or endpoint, ranking x402 APIs, inspecting Bazaar MCP search results, generating markdown/json audit reports, or setting CI thresholds for Bazaar quality.
---
# Bazaar Doctor

## Use This Skill When

Use Bazaar Doctor when the user wants to:

- audit x402 or CDP Bazaar services
- rank services by quality, discoverability, risk, confidence, or agent readiness
- validate a merchant's indexed resources
- check a single paid endpoint before launch
- inspect Bazaar MCP `search_resources` results before an agent tries paid `proxy_tool_call`
- generate a report in `text`, `json`, `ndjson`, or `markdown`
- gate a CI workflow with a minimum readiness threshold

## Defaults

- Prefer running the real CLI instead of reproducing its logic manually.
- If working from this source tree, use the repository root as the working directory.
- In the source tree, prefer `npm run doctor -- <args>` after `npm install`.
- If Bazaar Doctor is installed into another Node project, prefer `npx bazaar-doctor <args>`.
- If it is globally installed, prefer the plain `bazaar-doctor <args>` entrypoint.
- Do not invent scores, liveness results, payment-challenge details, risk levels, confidence scores, badges, or transaction proof. Run the tool and report what it returned.

## Safety And Scope

- Bazaar Doctor is read-only. It does not attach a wallet or pay for services.
- Live probes use unauthenticated `GET` requests.
- `mcp-search` is also safe: it initializes the Bazaar MCP server and calls `search_resources`, but it does not execute paid `proxy_tool_call`.
- Templated routes may be reported as `templated_url`.
- `POST` / `PUT` / `PATCH` routes without safe sample bodies may be reported as `requires_request_body`.
- If the user wants to prove an end-to-end x402 payment or settlement, Bazaar Doctor alone is not enough; use a dedicated buyer/server test flow.

## Pick The Right Command

### `scan`

Use for semantic search over the Bazaar.

```bash
bazaar-doctor scan --query "crypto news" --limit 10
```

Good for:

- "What are the best x402 crypto news services?"
- "Audit the top Bazaar results for this use case."

### `catalog`

Use for paginated sweeps across the indexed catalog.

```bash
bazaar-doctor catalog --limit 100 --page-size 100 --concurrency 16
```

Good for:

- "Audit the full Bazaar."
- "Generate a leaderboard or cleanup list."

### `merchant`

Use for one `payTo` address.

```bash
bazaar-doctor merchant 0x209693Bc6afc0C5328bA36FaF03C514EF312287C
```

Good for:

- "What resources has this seller published?"
- "Why is this merchant scoring poorly?"

### `url`

Use for pre-publish validation of a single endpoint.

```bash
bazaar-doctor url https://example.com/paid --metadata-json '{"description":"Paid weather API"}'
```

Good for:

- "Can you validate this route before we list it?"
- "Is this endpoint returning a proper payment challenge?"

### `mcp-search`

Use for the agent-facing Bazaar MCP discovery surface.

```bash
bazaar-doctor mcp-search --query "crypto news" --limit 5
```

Good for:

- "Can agents discover payable tools for this use case?"
- "Does Bazaar MCP return `search_resources` results with x402 payment metadata?"
- "Before paying through `proxy_tool_call`, what tool names and schemas does Bazaar expose?"

## Pick The Right Output

- `text`: best for interactive use and quick summaries
- `json`: best for full-fidelity machine-readable output
- `ndjson`: best for pipelines, logging, and downstream analytics
- `markdown`: best for PRs, docs, Slack canvases, and manual review

Examples:

```bash
bazaar-doctor catalog --limit 25 --output markdown > report.md
bazaar-doctor scan --query "wallet analytics" --output json
bazaar-doctor scan --query "trending tokens" --output ndjson --fail-under 70
```

## What To Report Back

When summarizing results, prefer these fields:

- source audited
- number of services audited
- average score
- risk counts and average confidence
- number of `402` payment challenges observed
- number of unreachable services
- notable verification badges such as `live_payment_challenge`, `mcp_payment_metadata`, or `settlement_verified`
- lowest-scoring services
- top issue or recommendation per low-scoring service
- whether `--fail-under` was breached
- for `mcp-search`: whether `search_resources` and `proxy_tool_call` are present, how many tools were returned, and whether those tools include payment metadata

Each audit result has both a readiness score and a risk layer:

- `risk_level`: `low_risk`, `medium_risk`, `high_risk`, or `not_agent_ready`
- `confidence_score`: how much concrete evidence the audit observed
- `badges`: proof points like `payment_required_decoded`, `indexed_in_bazaar`, or `mcp_input_schema`

## CI Usage

Use `--fail-under` when the user wants a gate:

```bash
bazaar-doctor scan --query "crypto news" --limit 10 --output ndjson --fail-under 80
```

Exit codes:

- `0`: success
- `1`: runtime or input error
- `2`: at least one service scored below threshold

## Installation

If the CLI is not available yet:

```bash
npm install
```

For source-checkout usage:

```bash
npm run doctor -- --version
```

For another Node project that installs Bazaar Doctor as a dependency:

```bash
npx bazaar-doctor --version
```

`npm install` bootstraps a private Python runtime automatically, but Python 3.10+ still needs to be present on the machine.

## Examples

See [examples.md](examples.md) for prompt-to-command examples.
