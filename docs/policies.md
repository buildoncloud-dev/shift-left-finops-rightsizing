# Policy catalogue

All policies are Rego v1, executed by Conftest 0.71.1. Kubernetes policies live in
`policies/kubernetes/`, cost policies in `policies/infracost/`. Every rule emits a
human-readable message that is reused verbatim in the PR comment.

## Kubernetes policies

| ID | Rule | Severity | Intent | Example failure |
|---|---|---|---|---|
| K8S-001 | `resources.rego` — requests and limits required | high | Scheduling and cost need explicit CPU/memory requests; limits bound blast radius. | `container "api" is missing resources.limits.memory` |
| K8S-002 | `limit_ratio.rego` — `limit <= 2 × request` | medium | A large limit/request gap hides over-provisioning and lets one workload claim burst capacity. | `CPU limit 500m is more than 2x request 100m` |
| K8S-003 | `image_tag.rego` — no `latest`, no untagged images | high | Mutable tags make rollbacks and cost attribution non-reproducible. Digest pins are allowed. | `container "api" uses the mutable latest tag` |
| K8S-004 | `cost_center.rego` — `cost-center: cc-*` | high | Spend cannot be allocated without a stable label. | `missing or invalid cost-center label` |

### Scope

- Applies to `Deployment`, `StatefulSet`, `DaemonSet`, `Job`, `CronJob`.
- Checks both `containers` and `initContainers`.
- CronJob pod specs are resolved through `spec.jobTemplate.spec.template.spec`.
- Missing resource fields are reported once per container per field, not as a crash.

### Deliberate choices

- **2× ratio, not 1×.** Guaranteed QoS is not mandatory; bursty services need headroom. 2×
  is the boundary at which the request stops being a meaningful capacity signal.
- **Digest pins are allowed.** `image:tag@sha256:...` is immutable even if the tag is later
  moved, so it satisfies reproducibility.
- **Label format is strict.** `cc-<lowercase-name>` prevents `cost-center: "TBD"` and keeps
  showback joins predictable.

## Cost policy

| ID | Rule | Severity | Intent |
|---|---|---|---|
| COST-001 | `cost_budget.rego` — monthly increase ≤ `$75` | high | A PR must not silently add more than the team's monthly budget delta. |
| COST-002 | `cost_budget.rego` — resulting total ≤ `$600` | high | Even a sequence of small PRs cannot drift past an absolute ceiling. |

Budget values are data, not code: `policies/data/budget.json`.

```json
{
  "budget": {
    "maxMonthlyIncreaseUsd": 75,
    "maxTotalMonthlyCostUsd": 600
  }
}
```

Conftest invocation:

```bash
conftest test results/infracost-pr-bad.json \
  --policy policies/infracost \
  --data policies/data/budget.json
```

The policy reads `input.diffTotalMonthlyCost` and `input.totalMonthlyCost`; it does not care
whether the JSON came from the real Infracost CLI or `scripts/infracost_mock.py`.

## Expected outcomes (asserted by CI)

| Fixture | Command | Expected |
|---|---|---|
| `fixtures/k8s/good` | `conftest test --policy policies/kubernetes fixtures/k8s/good` | exit 0 |
| `fixtures/k8s/bad` | same against `fixtures/k8s/bad` | exit 1, 9 violations across all 4 categories |
| `generated/workloads` | same against generated overlay | exit 0 |
| `terraform/pr-good` | `infracost_mock.py diff` + Conftest | within +$75 and <$600 |
| `terraform/pr-bad` | same | blocked, +$621.53/mo |

Run all of them with:

```bash
make test-offline
```

## Adding a policy

1. Add `<name>.rego` under `policies/kubernetes/` or `policies/infracost/`.
2. Use `package main`, `import rego.v1`, and a `deny contains msg if { ... }` rule.
3. Add a `# METADATA` block with title, description, severity and category.
4. Add a good and a bad fixture. Bad fixtures should trigger exactly the new category.
5. Extend `scripts/policy_assert.py` if the new rule needs a distinct assertion.
6. Run `make test-offline`; the bad set must still fail.

## Why Conftest/Rego

- One engine for Kubernetes YAML and Infracost JSON.
- Policies are versioned with the repo and reviewed like code.
- `conftest test` is file-based, so CI needs no cluster and no cloud credentials.
- The same policy can run in an admission controller later without a rewrite.
