# ADR 0002 — VPA in recommendation-only mode

## Status
Accepted.

## Context
VPA can recommend, evict and mutate. Automatic mutation would bypass the PR review and cost
policy gate, and could fight GitOps or HPA ownership.

## Decision
Run only the VPA recommender. Set `updater.enabled=false` and
`admissionController.enabled=false`. Every VPA created by Goldilocks uses `updateMode: Off`.
Use the recommender's `status.recommendation` as the data source.

## Consequences
- Recommendations are advisory; a human (or a PR) applies them.
- The cost gate remains the only mutation path for right-sizing.
- No pod evictions, no admission webhook, fewer moving parts.
- The cluster does not automatically converge to the recommendation; this is intentional.
