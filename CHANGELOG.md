# Changelog

All notable changes to Bazaar Doctor are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-04-25

### Added

- `mcp-search` command for safe Bazaar MCP inspection via `search_resources`.
- Risk levels, confidence scores, and verification badges on REST and MCP audit results.
- Animated CLI banner with ASCII logo and a "Created by Esteban" credit.
- Background spinner (braille frames) during scan/catalog/merchant/url runs.
- Color-coded grade markers (A/B/C/D/F) in the text report.
- Completion line showing service count, duration, and average score.
- `NO_COLOR` and `BAZAAR_DOCTOR_NO_ANIMATE` environment escape hatches.
- Animations are limited to `--output text` on a TTY and silenced under `--quiet`.

### Verified

- Real Base Sepolia x402 testnet payment end-to-end (USDC settlement on Base Sepolia)
  using the x402.org facilitator and a CDP-faucet-funded ephemeral key.
- Fresh multi-route Base Sepolia verification after MCP readiness work, with two successful
  settlements and matching buyer/seller USDC deltas.

### Changed

- Scoring now recognizes the broader CDP-supported x402 network set instead of treating Base
  and Base Sepolia as the only first-class paths.
- Seller remediation now calls out CDP Facilitator settlement, Bazaar extension registration,
  and `EXTENSION-RESPONSES` validation.

## [0.2.0] - 2026-04-25

### Added

- Decoding of x402 `PAYMENT-REQUIRED` and `X-PAYMENT-REQUIRED` headers (v1 and v2).
- Validation of decoded payment requirements (scheme, network, asset, payTo, amount, x402 version).
- Concurrent probing using a thread pool (`--concurrency`).
- HTTP retry with exponential backoff (`--max-retries`) and configurable redirect following.
- Catalog and merchant subcommands that use CDP Bazaar discovery endpoints.
- CI-friendly `--fail-under` threshold and structured exit codes.
- Output formats: `text`, `json`, `ndjson`, and `markdown`.
- Structured logging with `--verbose` and `--quiet`.
- Comprehensive offline test suite (no network required).

### Changed

- Probe defaults changed from `HEAD` to `GET` to match how x402 clients trigger payment challenges.
- Templated Bazaar URLs (e.g. `/news/type/:type`) are now reported as `templated_url` instead of being marked dead.
- README rewritten with current limitations and operational guidance.

## [0.1.0] - 2026-04-25

### Added

- Initial Bazaar Doctor CLI with single-URL and Bazaar search auditing.
- Liveness probing, payment requirement scoring, metadata scoring, agent readiness scoring.
- Starter `declareDiscoveryExtension` snippet generation for missing metadata.
