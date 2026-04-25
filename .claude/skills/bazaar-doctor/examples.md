# Bazaar Doctor Examples

## Audit Bazaar search results

User request:

> Audit the top Bazaar services for crypto news and tell me which ones are actually usable.

Command:

```bash
bazaar-doctor scan --query "crypto news" --limit 10
```

## Generate a paste-ready report

User request:

> Give me a markdown report I can drop into Slack or a PR.

Command:

```bash
bazaar-doctor catalog --limit 50 --page-size 50 --output markdown > report.md
```

## Audit one seller

User request:

> Check everything published by this merchant and explain the weak spots.

Command:

```bash
bazaar-doctor merchant 0x209693Bc6afc0C5328bA36FaF03C514EF312287C
```

## Validate one endpoint before launch

User request:

> Validate this paid API before we list it in Bazaar.

Command:

```bash
bazaar-doctor url https://example.com/paid --metadata-json '{"description":"Paid weather API"}'
```

## Inspect Bazaar MCP discovery

User request:

> Can agents discover payable crypto news tools through Bazaar MCP?

Command:

```bash
bazaar-doctor mcp-search --query "crypto news" --limit 5
```

## Use as a CI gate

User request:

> Fail the job if any search result scores under 80.

Command:

```bash
bazaar-doctor scan --query "wallet analytics" --limit 10 --output ndjson --fail-under 80
```
