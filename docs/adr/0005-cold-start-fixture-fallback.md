# ADR 0005 — Explicit fixture fallback for the VPA cold start

## Status
Accepted.

## Context
VPA needs usage history. Even with a 10 s recommender interval and immediate stress load, a
cold cluster can expose only the startup floors (5m CPU / 20Mi memory) for longer than a
5-minute demo budget. A hang or a silent zero would make the whole pipeline untrustworthy.

## Decision
Poll for up to 300 s and require every target to rise above 50m CPU / 15Mi memory. If the
window expires, export the committed `fixtures/vpa/recommendations.json` with
`source: fixture-fallback` and a `fallbackReason`. Downstream conversion, policy checks and
the report run unchanged. `docs/RESULTS.md` displays a prominent provenance banner.

## Consequences
- The demo always completes and downstream steps are verifiable.
- Fixture-backed numbers are never presented as live.
- A production system should alert whenever the fallback path is used, and should not accept
  fixture data for a real right-sizing decision.
