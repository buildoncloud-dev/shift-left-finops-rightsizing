# ADR 0003 — Conftest/Rego as the single policy engine

## Status
Accepted.

## Context
The gate must evaluate Kubernetes YAML and Infracost JSON. Two policy engines would duplicate
review, testing and exception handling.

## Decision
Use Conftest with Rego v1 for both input types. Package every rule as `package main` with a
`deny contains msg if` rule and metadata. Budget thresholds live in
`policies/data/budget.json`, not in code.

## Consequences
- One language, one test command, one CI step.
- Policies are file-based and need no cluster or cloud credentials.
- Rego has a learning curve, and quantity parsing (CPU millicores, memory units) must be
  implemented carefully; this is isolated in `limit_ratio.rego`.
- The same policy can later run in an admission controller without a rewrite.
