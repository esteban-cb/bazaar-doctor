# Bazaar Doctor

Bazaar Doctor is a production-grade CLI that audits x402 services indexed in the [CDP Bazaar](https://docs.cdp.coinbase.com/x402/bazaar) for the signals that actually decide whether agents can use them in production: endpoint liveness, x402 payment challenge quality, discovery metadata quality, and agent readiness.

If x402 demos prove the happy path, Bazaar Doctor is the quality gate that keeps the Bazaar usable after the demo.

- Safe by default: read-only, no wallet attached, no payments sent
- Zero runtime dependencies
- Supports `scan`, `catalog`, `merchant`, `url`, and `mcp-search` workflows
- Concurrent probes with retries, redirects, and CI-friendly exit codes
- Human and machine outputs: `text`, `json`, `ndjson`, and `markdown`

Interactive text mode also includes an animated banner, spinner, colorized grades, and the `Created by Esteban` CLI credit.

## Why This Exists

CDP already gives developers the primitives to build x402 sellers and buyers. The gap is what happens after launch:

- Dead or abandoned endpoints waste agent spend.
- Some services are indexed but underspecified, which hurts search quality and agent reliability.
- Payment requirement bugs are easy to miss until a buyer actually tries to pay.
- Bazaar and marketplace teams need a fast way to rank quality, gate regressions, and spot cleanup work.

Bazaar Doctor turns those problems into a concrete score, a list of issues, and recommended next steps.

## Why CDP Should Care

Bazaar Doctor makes the ecosystem better in three ways:

- It improves trust in discovery by surfacing dead, broken, or misleading services.
- It helps sellers fix metadata and payment setup before their service gets promoted.
- It gives internal teams a lightweight quality signal they can use in demos, CI, curation, and marketplace operations.

## Screenshots

![Live Bazaar Doctor scan against CDP Bazaar](docs/images/scan-sample.svg)

*Live scan against the public CDP Bazaar search endpoint for `crypto news`, captured from the actual CLI output on Apr 25, 2026.*

![End-to-end Base Sepolia verification summary](docs/images/testnet-verification.svg)

*End-to-end x402 verification summary from the real Base Sepolia payment run used to validate the README.*

![Base Sepolia settlement proof](docs/images/testnet-settlement-proof.svg)

*Onchain receipt details read back from Base Sepolia RPC for the exact settlement transaction used in the verification run.*

The transaction visuals above are rendered from the exact command output and RPC receipt data captured during the Apr 25, 2026 verification session.

## Install

Bazaar Doctor now has an npm wrapper, so the default install path can be Node-native even though the audit engine is still implemented in Python.

### From This Repo

If someone clones this repository, install Bazaar Doctor like this:

```bash
cd bazaar-doctor
npm install
npm run doctor -- --version
```

Then run it from the source checkout with:

```bash
npm run doctor -- scan --query "crypto news" --limit 5
```

### From Another Node Project

If another project wants to consume Bazaar Doctor as a dependency, install it from a local path, git URL, or packed tarball. Example with a local path:

```bash
npm install /absolute/path/to/bazaar-doctor
npx bazaar-doctor --version
npx bazaar-doctor scan --query "crypto news" --limit 5
```

That external-project flow was verified in a fresh temp project during this session.

### Optional Global Install

If someone wants the bare `bazaar-doctor` command on their PATH:

```bash
npm install -g .
bazaar-doctor --version
```

### Dev Tooling

The base `npm install` sets up runtime use only. If they also want `pytest` and `ruff` inside the managed Python runtime:

```bash
cd bazaar-doctor
npm run setup:dev
```

### What npm Is Doing Under The Hood

`npm install` bootstraps a private Python virtualenv at `.bazaar-doctor-venv` and installs the Python package into it automatically.

That means:

- Node `18+` is required for the npm wrapper
- Python `3.10+` still needs to be installed on the machine
- if Python is not on the default PATH, set `BAZAAR_DOCTOR_PYTHON=/path/to/python3`

No API keys, wallet credentials, or CDP auth are required for normal auditing. Bazaar Doctor uses the public CDP Bazaar discovery endpoints and unauthenticated live probes.

## Install And Use In 60 Seconds

```bash
cd bazaar-doctor
npm install
npm run doctor -- --version
npm run doctor -- scan --query "crypto news" --limit 5
```

That first `scan` command is the easiest way to understand the tool. It searches the public Bazaar for services matching a query, probes each matching endpoint, and prints a readiness report with scores and next steps.

## Claude And Codex Agent Guidance

Bazaar Doctor includes guidance files for agents that clone, vendor, or install this project:

- `AGENTS.md` gives Codex-style coding agents a repo-level operating guide.
- `.claude/skills/bazaar-doctor/SKILL.md` gives Claude-style agents a skill for choosing the right Bazaar Doctor command.
- `.claude/skills/bazaar-doctor/examples.md` maps common user prompts to concrete commands.

If another project vendors Bazaar Doctor, copy `AGENTS.md` and the `.claude/skills/bazaar-doctor/` directory into that project so Claude and Codex can use the CLI correctly.

## Quickstart

Once installed, use one of these command forms:

- source checkout: `npm run doctor -- <args>`
- installed into another Node project: `npx bazaar-doctor <args>`
- globally installed: `bazaar-doctor <args>`

```bash
# Search the Bazaar and audit the matching services
bazaar-doctor scan --query "crypto news" --limit 10

# Walk the catalog with live probes
bazaar-doctor catalog --limit 100 --page-size 100 --concurrency 16 --output markdown > report.md

# Audit every resource for one merchant
bazaar-doctor merchant 0x209693Bc6afc0C5328bA36FaF03C514EF312287C

# Validate a single endpoint before publishing it
bazaar-doctor url https://example.com/paid --metadata-json '{"description":"Paid weather API"}'

# Inspect the agent-facing Bazaar MCP search surface
bazaar-doctor mcp-search --query "weather forecast" --limit 5

# Use it as a CI gate
bazaar-doctor scan --query "trending tokens" --limit 20 --output ndjson --fail-under 70
```

## How To Use It

Think of Bazaar Doctor as a read-only auditor for x402 services.

1. Install the CLI.
2. Pick the scope you want to inspect.
3. Run the matching subcommand.
4. Read the score breakdown and the recommendations.
5. Optionally export the results as JSON, NDJSON, or Markdown for CI or reporting.

The five main ways people use it are:

- `scan`: "Show me the best or worst Bazaar services for a topic."
- `catalog`: "Sweep a chunk of the Bazaar and build a report."
- `merchant`: "Audit everything published by one seller."
- `url`: "Validate this one endpoint before I publish it."
- `mcp-search`: "Check whether Bazaar's agent-facing MCP search returns payable tool descriptions."

### Typical User Flows

`I want to see whether a category of services is actually healthy`

```bash
bazaar-doctor scan --query "wallet analytics" --limit 10
```

`I want a report I can paste into Slack, a PR, or a doc`

```bash
bazaar-doctor catalog --limit 25 --output markdown > report.md
```

`I want to check one merchant's quality`

```bash
bazaar-doctor merchant 0x209693Bc6afc0C5328bA36FaF03C514EF312287C
```

`I want to validate one endpoint before listing it in Bazaar`

```bash
bazaar-doctor url https://example.com/paid --metadata-json '{"description":"Paid weather API"}'
```

### What The Output Means

Each result gives you:

- a total score out of `100`
- a letter grade from `A` to `F`
- a risk level: `low_risk`, `medium_risk`, `high_risk`, or `not_agent_ready`
- a confidence score out of `100`
- verification badges such as `live_payment_challenge`, `payment_required_decoded`, `mcp_payment_metadata`, `indexed_in_bazaar`, and `settlement_verified`
- the live probe result
- a bucket-by-bucket score breakdown
- the top issues found
- recommended next steps

In practice:

- high scores usually mean the service is reachable, returns a real `402` payment challenge, and has usable metadata
- mid scores usually mean the service works but has metadata or discovery gaps
- low scores usually mean the endpoint is dead, unreachable, templated, auth-gated before payment, or poorly specified

### Risk, Confidence, And Badges

The readiness score answers: "How good is this service for agents?"

The risk layer answers: "How safe is it for an agent or curator to trust this result?"

- `risk_level` separates quality from operational risk. A service can have a decent score but still be `medium_risk` if the audit had weak evidence, missing schemas, or uncertain probe coverage.
- `confidence_score` measures how much evidence Bazaar Doctor actually observed. Live `402` challenges, decoded payment requirements, indexed metadata, and structured schemas raise confidence. Templated URLs, missing probes, malformed headers, and unreachable endpoints lower confidence.
- `badges` make important proof points explicit. `live_payment_challenge` means the endpoint returned a payable `402`; `payment_required_decoded` means the challenge was parseable; `mcp_payment_metadata` means Bazaar MCP exposed x402 metadata; `settlement_verified` is reserved for audits that include external settlement proof.

This gives you a stronger Coinbase-facing story than a single score: `Readiness Score + Risk Level + Confidence + Verification Badges`.

### Common Flags

- `--output text` for interactive terminal use
- `--output json` for full machine-readable output
- `--output ndjson` for pipelines and CI systems
- `--output markdown` for reports
- `--fail-under 80` to fail CI if any audited service scores below `80`
- `--no-probe` to score metadata only
- `--concurrency 16` to probe more services in parallel
- `mcp-search --query "..."` to inspect the Bazaar MCP `search_resources` surface safely

If you are in the source checkout, prepend those examples with `npm run doctor --`.

Supported subcommands:

- `scan`: semantic search through CDP Bazaar and audit the results
- `catalog`: walk the paginated Bazaar catalog and audit every resource
- `merchant`: audit every Bazaar resource for a single `payTo` address
- `url`: audit one resource URL without querying Bazaar first
- `mcp-search`: initialize the Bazaar MCP server, confirm `search_resources` / `proxy_tool_call`, and inspect agent-facing tool descriptions

Useful global flags:

- `--output {text,json,ndjson,markdown}`
- `--no-probe`
- `--timeout`, `--max-retries`, `--concurrency`
- `--discovery-base-url`
- `--fail-under SCORE`
- `-v`, `-vv`, `--quiet`

## What It Checks

Bazaar Doctor scores services across five buckets:

- `Liveness` (30 points): is the endpoint reachable, and does it return a `402 Payment Required` challenge with decodable x402 payment requirements?
- `Payment` (20 points): does the resource advertise usable `accepts` data, a CDP-supported x402 network/scheme, and consistency between Bazaar metadata and the live challenge?
- `Metadata` (25 points): does the service provide description, input schema, output schema/example, artwork metadata, and x402 v2 discovery signals?
- `Discoverability` (15 points): is the URL valid, indexed, typed correctly, and fresh enough to trust?
- `Agent readiness` (10 points): is the route cheap enough to test, structured enough to call programmatically, and compatible with CDP-supported x402 clients?

It also handles common Bazaar failure modes gracefully:

- templated URLs like `/news/type/:type`
- `POST`/`PUT`/`PATCH` endpoints that need request bodies
- redirects, timeouts, `429`s, and transient `5xx`s
- auth-gated endpoints that block before payment
- invalid or malformed `PAYMENT-REQUIRED` payloads

Letter grades are simple: `A >= 90`, `B >= 80`, `C >= 70`, `D >= 60`, `F < 60`.

## How It Works

1. `Discover resources`

   Bazaar Doctor can start from Bazaar search, the full catalog, a merchant address, or a single URL.

   ```python
   from bazaar_doctor.client import BazaarClient

   client = BazaarClient(timeout_seconds=5, max_retries=2)
   resources = client.search("crypto news", limit=3)
   ```

2. `Normalize the metadata`

   CDP Bazaar metadata is not always shaped the same way. Bazaar Doctor flattens useful fields from top-level `metadata`, top-level `description`, `extensions.outputSchema`, `extensions.bazaar`, and per-`accepts` extension blocks into one consistent metadata object before scoring.

3. `Probe the live endpoint`

   The tool sends an unauthenticated `GET` request, follows redirects by default, retries transient failures, and records the best signal it can observe without paying.

   ```python
   from bazaar_doctor.probe import probe_url

   probe = probe_url("https://x402.coinstats.app/news", timeout_seconds=5, max_retries=2)
   print(probe.status, probe.http_status, probe.payment_required)
   ```

4. `Decode the x402 challenge`

   Bazaar Doctor supports both `PAYMENT-REQUIRED` (v2) and `X-PAYMENT-REQUIRED` (v1), plus a v1 JSON body fallback for `402` responses that omit the header.

   ```python
   from bazaar_doctor.headers import validate_payment_requirements

   issues, recommendations = validate_payment_requirements(probe.payment_requirements)
   print(issues, recommendations)
   ```

5. `Score and render`

   Once the probe and metadata are normalized, the tool scores the service, assigns a risk level, calculates confidence, adds verification badges, generates recommendations, and renders the results in text, JSON, NDJSON, or Markdown.

   ```python
   from bazaar_doctor.runner import run_audit

   run = run_audit(
       resources,
       source="cdp-search:crypto news",
       probe=True,
       concurrency=3,
       timeout_seconds=5,
       max_retries=2,
   )
   print(run.to_dict()["summary"])
   ```

6. `Inspect the agent-facing MCP surface`

   The CDP Bazaar MCP server exposes `search_resources` for discovery and `proxy_tool_call` for paid execution. Bazaar Doctor's `mcp-search` command performs the safe half of that flow: it initializes the MCP endpoint, confirms both built-in tools exist, calls `search_resources`, and checks that returned tool descriptions include x402 payment metadata and input schemas. MCP tool results also receive `risk_level`, `confidence_score`, and badges such as `mcp_discovered`, `mcp_payment_metadata`, and `mcp_input_schema`.

   ```bash
   bazaar-doctor mcp-search --query "crypto news" --limit 5 --output json
   ```

   It deliberately does not call `proxy_tool_call` by default because that path requires a funded wallet and may settle a payment. Use a dedicated buyer flow when you want paid execution proof.

A typical summary object looks like this:

```json
{
  "average_score": 91.0,
  "average_confidence": 91.7,
  "min_score": 79,
  "max_score": 97,
  "risk_counts": {
    "low_risk": 2,
    "medium_risk": 1,
    "high_risk": 0,
    "not_agent_ready": 0
  },
  "payable": 2,
  "settlement_verified": 0,
  "unreachable": 0,
  "below_threshold": null
}
```

## Example Output

```text
Bazaar Doctor
Source: https://api.cdp.coinbase.com/platform/v2/x402/discovery/search query='crypto news'
Audited services: 3

Average readiness score: 91.0/100
Average confidence: 91.7/100
Risk counts: low_risk=2, medium_risk=1, high_risk=0, not_agent_ready=0
Payment challenges observed: 2
Settlement verified: 0
Unreachable services: 0

Lowest-scoring services

- 79/100 [C] https://x402.coinstats.app/news/type/:type
  Risk: medium_risk · confidence 75/100
  Probe: templated_url (templated_url)
  Score: live 12/30, payment 20/20, metadata 22/25, discovery 15/15, agent 10/10
  Badges: read_only_audit, x402_v2, cdp_supported_network, cdp_supported_scheme, low_cost
```

## Real Testnet Verification

Bazaar Doctor itself does not pay for services. It is intentionally safe and read-only.

To verify that its scoring assumptions match a real x402 flow, I also ran a separate end-to-end Base Sepolia test using a local Flask x402 server, `x402.org/facilitator`, and a CDP-faucet-funded ephemeral buyer wallet. That run proved the full buyer flow: initial request, `402 Payment Required`, paid retry, settlement, and `PAYMENT-RESPONSE`.

Verification facts from the real run:

- Settlement transaction: [`0x1ed9b36b6873a8dcf60ab62730de039ccaef0d9fa61f0017ed2632cda279f882`](https://sepolia.basescan.org/tx/0x1ed9b36b6873a8dcf60ab62730de039ccaef0d9fa61f0017ed2632cda279f882)
- Block: `40683508`
- Buyer: `0xbB909113484E2D64AC0d8A377224188d74e5f92a`
- Recipient: `0x43D257A6398bDf3dB60edDa1C306CC786Fc39a00`
- Asset: Base Sepolia USDC at `0x036CbD53842c5426634e7929541eC2318f3dCF7e`
- Transfer: `1000` base units = `0.001` testnet USDC
- Buyer USDC: `1000000 -> 999000`
- Recipient USDC: `0 -> 1000`
- HTTP result after paid retry: `200`
- Response header: `PAYMENT-RESPONSE` present

That proof matters because Bazaar Doctor rewards the same signals a real x402 buyer depends on: a valid `402` challenge, coherent payment metadata, supported network information, and structured responses that agents can consume.

I also re-ran the testnet proof after adding MCP readiness checks, using two fresh paid routes and a new ephemeral buyer wallet. Both routes were audited through the npm wrapper first, then paid on Base Sepolia:

- `headline` route: [`0xf98c1b46b7b4833f7022256e91f5f66f908f4689306de5834f6417d9569d1d99`](https://sepolia.basescan.org/tx/0xf98c1b46b7b4833f7022256e91f5f66f908f4689306de5834f6417d9569d1d99), `1500` base units transferred
- `quote` route: [`0x3357338c39e2a3f226f907899852778cd1db1d697e49623aeaaf4b6a868bc012`](https://sepolia.basescan.org/tx/0x3357338c39e2a3f226f907899852778cd1db1d697e49623aeaaf4b6a868bc012), `2500` base units transferred

## Output Formats

- `text`: default interactive report with banner, spinner, colorized grades, and condensed recommendations
- `json`: full audit run with summary, risk counts, confidence, badges, score breakdowns, issues, recommendations, and probe metadata
- `ndjson`: line-delimited output that is easy to ship into Datadog, Snowflake, or Databricks
- `markdown`: paste-ready report for PRs, Slack canvases, or manual review workflows

## CI and Exit Codes

Bazaar Doctor is built to work in CI:

```bash
bazaar-doctor scan --query "crypto news" --limit 10 --output ndjson --fail-under 80
```

Exit behavior:

- `0`: success
- `1`: runtime error or invalid input
- `2`: one or more services scored below `--fail-under`

## Fixing Low Scores

When a service is missing good Bazaar metadata, Bazaar Doctor emits a starter snippet that sellers can use as a baseline:

```javascript
// Server setup still needs:
// - bazaarResourceServerExtension registered on the x402 resource server
// - CDP Facilitator verify/settle URL: https://api.cdp.coinbase.com/platform/v2/x402
// - at least one successful settle so CDP can index the route
// - EXTENSION-RESPONSES checked after verify/settle to confirm Bazaar accepted the metadata
declareDiscoveryExtension({
  input: { query: "example request" },
  inputSchema: {
    properties: {
      query: {
        type: "string",
        description: "What the buyer wants this service to process"
      }
    },
    required: ["query"]
  },
  output: {
    example: { result: "example response" },
    schema: {
      properties: {
        result: { type: "string" }
      },
      required: ["result"]
    }
  },
  description: "Describe the job this paid API performs for an AI agent."
})
```

That makes Bazaar Doctor useful as both an auditor and a seller-enablement tool. The important CDP-specific detail is that discovery is settlement-driven: declaring metadata is necessary, but the route appears in Bazaar only after a successful CDP Facilitator settlement for a Bazaar-enabled route.

## Architecture

```text
bazaar_doctor/
  __main__.py    # module entrypoint with correct exit-code propagation
  cli.py         # argparse, command dispatch, output selection, UX
  client.py      # CDP Bazaar search/catalog/merchant client with retries
  mcp.py         # safe Bazaar MCP initialize/tools/list/search_resources inspection
  probe.py       # unauthenticated HTTP probing with retries and redirects
  headers.py     # x402 v1/v2 payment challenge decoding and validation
  scoring.py     # readiness scoring and remediation snippet generation
  runner.py      # concurrent audit orchestration
  report.py      # text / json / ndjson / markdown renderers
  models.py      # normalized dataclasses and metadata shaping
  _logging.py    # structured stderr logging
  _ui.py         # animated banner, spinner, grade rendering, credit
tests/
  ...            # offline pytest suite with mocked network edges
```

## Development

```bash
make dev
make lint
make test
make smoke
```

Notes:

- `make test` is fully offline.
- Probe tests use an in-process HTTP server.
- Client tests mock `urlopen`.
- `make smoke` performs a small live scan against the public CDP Bazaar discovery API.
- `npm run doctor -- mcp-search --query "crypto news" --limit 2 --output json` performs a safe live Bazaar MCP search inspection.

## Limitations

Bazaar Doctor is deliberately conservative:

- It does not attach a wallet, sign payments, or settle transactions during audits.
- `mcp-search` verifies Bazaar MCP discovery, but it does not execute paid `proxy_tool_call` calls.
- It does not safely probe `POST`/`PUT`/`PATCH` endpoints unless sample request-body support is added.
- It can price stablecoin-like assets when the metadata is explicit, but affordability scoring depends on the advertised payment fields being sane.
- It validates the payment challenge shape, not the seller's full business logic.

Those constraints are intentional. The goal is to make the default audit safe enough for CI and broad catalog sweeps.

## References

- [x402 docs](https://docs.x402.org/introduction)
- [x402 reference repo](https://github.com/x402-foundation/x402)
- [CDP x402 overview](https://docs.cdp.coinbase.com/x402/welcome)
- [CDP Bazaar docs](https://docs.cdp.coinbase.com/x402/bazaar)
- [Agentic Wallet MCP](https://docs.cdp.coinbase.com/agentic-wallet/mcp/welcome)
