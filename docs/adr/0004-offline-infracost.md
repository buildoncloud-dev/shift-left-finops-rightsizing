# ADR 0004 — Offline Infracost model by default

## Status
Accepted.

## Context
Infracost's hosted pricing API requires an API key. CI and the local demo must work without a
secret, without network variance, and without `terraform init` or `terraform apply`.

## Decision
Implement `scripts/infracost_mock.py`, which parses the HCL subset used by the three sample
stacks and emits an Infracost-shaped breakdown/diff using
`fixtures/pricing/aws-prices.json`. The Rego budget policy consumes that JSON. A real CLI
path is provided in `scripts/infracost_real.sh` and activates only when `INFRACOST_API_KEY`
is set; the key is never committed.

## Consequences
- Deterministic, offline, fast tests.
- No key management in the default path.
- The mock does not resolve modules, `for_each`, dynamic blocks or provider defaults. It is a
  POC instrument, not a replacement for Infracost.
- Prices are static and must be refreshed deliberately when the fixture is updated.
