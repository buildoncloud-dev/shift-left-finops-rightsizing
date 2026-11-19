# Architecture

## Goals

1. Prove that VPA/Goldilocks recommendations can be turned into reviewable patches without
   enabling automatic pod mutation.
2. Enforce Kubernetes right-sizing and cost policy before merge, not after a bill arrives.
3. Run the whole loop locally, deterministically, in minutes.

## Non-goals

- Multi-tenant production hardening.
- Real AWS provisioning or Terraform apply.
- A billing-accurate cost model. The pricing fixtures are deliberately small and explicit.

## Components

| Layer | Component | Role |
|---|---|---|
| Runtime | kind 0.33.0 + node v1.34.11 | Single-node cluster, host port 18080 → nodePort 30080 |
| Metrics | metrics-server 0.9.0 | Resource metrics; `--kubelet-insecure-tls` for kind |
| Recommendation | VPA recommender 1.7.1 | `updateMode: Off`; 10 s recommender interval; no updater/admission |
| UI / controller | Goldilocks 11.3.1 | Creates one VPA per Deployment in a labelled namespace; dashboard |
| Workloads | 3 Deployments + load generator | Over-provisioned, under-provisioned, right-sized; stress-driven usage |
| Export | `collect_recommendations.py` | Normalizes VPA status + Deployment specs + QoS + cost |
| Conversion | `recommend_to_patch.py` | 10% buffer, floors, QoS preservation, patches + Kustomize overlay |
| K8s policy | Conftest + Rego v1 | Requests/limits, 2× ratio, image pinning, cost-center |
| IaC cost | `infracost_mock.py` | Direct HCL parse, static us-east-1 prices, Infracost-shaped JSON |
| Cost policy | Rego v1 | Monthly increase and absolute ceiling |
| CI | `ci/pr-check.sh` + GitHub Actions | Runs both gates, writes markdown, blocks on failure |

## Flow

```mermaid
sequenceDiagram
  participant Dev
  participant Cluster as kind cluster
  participant VPA
  participant Export as collect_recommendations.py
  participant Conv as recommend_to_patch.py
  participant Policy as Conftest/Rego
  participant CI as PR gate

  Dev->>Cluster: make up (workloads + stress)
  Cluster->>VPA: metrics every 15s, recommender loop 10s
  VPA-->>Export: VPA status.recommendation
  Export->>Export: normalize QoS + request-based cost
  Export->>Conv: results/recommendations.json
  Conv->>Conv: +10% buffer, floors, limits = 2x or == requests
  Conv->>Policy: generated/workloads + generated/patches
  Policy-->>CI: pass/fail
  Dev->>CI: PR with Terraform + K8s YAML
  CI->>CI: conftest + infracost mock + markdown comment
  CI-->>Dev: block or allow
```

## Phase and timeout model

- Every wait is `wait_for <description> <timeout> <command>` with a **2 s poll** and hard
  timeout. No fixed readiness sleeps.
- `run_phase.py` records `name`, `seconds`, `budgetSeconds`, `status`, `exitCode` and the
  command in `results/timings.jsonl`. `summary.py` aggregates into `results/summary.json`
  and prints a table; over-budget phases are flagged, never hidden.
- Cold `make up` budget: 720 s. Warm `make demo` budget: 900 s. Unit tests: 60 s.
- Preflight is capped at 120 s and checks the riskiest assumptions first: Docker reachable,
  ≥4 CPUs, ≥8 GiB memory, ≥5 GiB disk, port 18080 free, exact tool versions.

## Data contracts

### `results/recommendations.json`

```json
{
  "schemaVersion": 1,
  "source": "live-vpa | fixture-fallback",
  "fallbackReason": "optional",
  "namespace": "finops-demo",
  "costModel": { "hoursPerMonth": 730, "costPerVcpuHour": 0.048, "costPerGbHour": 0.012 },
  "workloads": [{
    "name": "over-provisioned",
    "qosClass": "Burstable",
    "current": { "cpu": "6", "memory": "6Gi" },
    "target": { "cpu": "2406m", "memory": "48Mi" },
    "containers": [{
      "name": "app",
      "current": { "requests": {}, "limits": {} },
      "vpa": { "lowerBound": {}, "target": {}, "upperBound": {} },
      "recommended": { "requests": {}, "limits": {}, "qosClass": "Burstable" }
    }],
    "currentMonthlyCostUsd": 262.80,
    "recommendedMonthlyCostUsd": 84.71
  }]
}
```

The file is the only input to the converter. It can be produced live or from
`fixtures/vpa/recommendations.json`; downstream code does not branch on provenance.
Provenance is carried explicitly so the report can label it.

### `generated/summary.json`

Adds the applied plan: buffered CPU/memory, patch path, manifest path and recalculated cost.
This is what `docs/RESULTS.md` uses, so the report cannot claim the raw VPA target as the
applied result.

### Infracost diff JSON

`infracost_mock.py diff` emits the subset of the Infracost schema the policy consumes:
`diffTotalMonthlyCost`, `totalMonthlyCost`, `baseTotalMonthlyCost`, `headTotalMonthlyCost`,
per-resource breakdowns. The Rego policy is deliberately unaware of whether the producer is
the real CLI or the mock.

## QoS preservation

| Current QoS | Applied limits | Result |
|---|---|---|
| Guaranteed (`requests == limits`) | `limits == requests` | Stays Guaranteed |
| Burstable | `limits = 2 × requests` | Stays Burstable, at the policy boundary |
| BestEffort | `limits = 2 × requests` | Becomes Burstable (an improvement) |

If VPA's target is below the current request, the safety buffer never pushes the applied
request above the current request. This prevents a "right-sized" workload from growing just
because of a generic 10% margin.

## Cold start and fallback

VPA needs usage history. The POC compresses that with:

- recommender interval 10 s,
- CPU/memory minimums 5m / 20Mi,
- stress pods that consume CPU and memory immediately,
- a 300 s polling window.

The first VPA status can be populated with **startup floors** (`5m`/`20Mi`) before real usage
arrives. The waiter therefore requires every target to rise above 50m CPU and 15Mi memory;
otherwise it keeps polling. If the window expires, `collect_recommendations.py` writes the
committed fixture with `source: fixture-fallback` and the reason, and `RESULTS.md` shows a
prominent provenance banner. A missing recommendation is never silently treated as zero.

## Security and safety

- No cloud credentials, no Terraform apply, no AWS API calls.
- No secret is required. `INFRACOST_API_KEY` is optional via `.env` and never read by default.
- VPA updater and admission controller are disabled; the only mutation is the generated
  overlay, which is reviewed as a PR.
- Conftest policies run on files, not a live cluster, so the gate is reproducible in CI.
- Generated manifests and patches are plain YAML; the converter never executes cluster-side
  mutations.

## Production path

1. Replace the static cost model with OpenCost/Kubecost allocation data.
2. Run VPA against long-term Prometheus history instead of the 10 s POC profile.
3. Replace kind with one real staging cluster; keep the same JSON contract.
4. Use `infracost breakdown --path` with a real API key in CI, retain the mock for offline
   unit tests.
5. Add a PR-time `git diff` scope so only changed workloads are evaluated.
