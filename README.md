# shift-left-finops-rightsizing

Right-size Kubernetes workloads from real usage and block expensive pull requests **before** merge.

This is a local, reproducible POC: kind on Windows 11 + WSL2, metrics-server, the VPA
recommender in recommendation-only mode, the Goldilocks dashboard, Conftest/Rego policy
gates, and a deterministic offline Infracost budget gate. No cloud account, no Terraform
apply, no paid API key.

## Why

Two failures usually sit between a FinOps dashboard and an actual cost reduction:

1. **Recommendations arrive too late.** Someone reads Goldilocks next quarter.
2. **Cost has no merge gate.** A PR raises monthly spend and nothing in CI objects.

This repo moves both left: usage → recommendation → patch → policy gate → PR comment.

## Architecture

```mermaid
flowchart LR
  subgraph cluster[kind cluster: finops-poc]
    ms[metrics-server]
    vpa[VPA recommender<br/>updateMode: Off]
    gold[Goldilocks<br/>controller + dashboard]
    wl[over-provisioned<br/>under-provisioned<br/>right-sized]
    load[load generator]
    ms -->|resource metrics| vpa
    vpa -->|VPA CR status| gold
    wl -->|usage| ms
    load --> ms
  end

  subgraph offline[Offline, no cluster]
    tf[terraform baseline<br/>pr-bad / pr-good]
    mock[Infracost mock<br/>HCL parser + price fixture]
    rego[Conftest / Rego<br/>K8s + cost budget]
    pr[ci/pr-check.sh<br/>GitHub Actions]
  end

  gold -->|export JSON| conv[recommend_to_patch.py]
  conv -->|patches + Kustomize overlay| rego
  tf --> mock --> rego
  rego --> pr
  pr -->|markdown summary| comment[PR comment]
```

**Data contract:** `results/recommendations.json` is the boundary between the live cluster
and everything downstream. It is schema-stable, so the same converter and policy tests run
against live VPA data or the committed fixture.

## Verified result (live run)

Measured on a single-node kind cluster, 3 workloads, 730 h/month, request-based reservation
cost from the documented `m5.xlarge` model:

| Workload | QoS | Requests before | Applied after | $/mo before | $/mo after | Δ |
|---|---|---|---:|---:|---:|---:|
| over-provisioned | Burstable | 6 / 6Gi | 2650m / 52Mi | $262.80 | $93.30 | -$169.50 |
| under-provisioned | Burstable | 250m / 64Mi | 650m / 134Mi | $9.31 | $23.92 | +$14.61 |
| right-sized | Guaranteed | 1250m / 20Mi | 1250m / 20Mi | $43.97 | $43.97 | +$0.00 |
| **total** | | | | **$316.08** | **$161.19** | **-$154.88** |

- Net reduction: **49.0%** of request-based reservation cost.
- The under-provisioned workload intentionally costs **more** after right-sizing. That is the
  point: spend follows demand, not the other way around.
- Cold `make up`: **132.8 s** across all phases (budget 720 s). Warm `make demo`: see
  [`docs/RESULTS.md`](docs/RESULTS.md) for the current timing table.

## Quick start

Prerequisites: Windows 11, WSL2 Ubuntu, Docker Desktop with WSL integration, GNU make,
Python 3.10+, `curl`, `tar`. The pinned CLI binaries are downloaded into `.tools/bin`;
install the one Python dependency with `python3 -m pip install --user -r requirements.txt`.

```bash
cd "/mnt/d/New folder (6)/2026-09-22/shift-left-finops-rightsizing"
python3 -m pip install --user -r requirements.txt
make tools          # pinned kind, helm, kubectl, conftest, infracost
make test-offline   # unit + policy + cost gate, no cluster, ~20s
make up             # kind + metrics-server + VPA + Goldilocks + workloads
make demo           # bad PR blocked, good PR passes, RESULTS.md refreshed
```

Goldilocks dashboard: <http://localhost:18080> (kind maps host 18080 → nodePort 30080).

On a host without GNU make, call the scripts directly:

```bash
bash scripts/bootstrap-tools.sh
bash scripts/policy_check.sh all
bash scripts/up.sh
bash scripts/demo.sh
```

## What `make up` does

| Phase | Budget | Behavior |
|---|---:|---|
| tools | 240 s | Downloads pinned binaries into `.tools/bin`; vendors Goldilocks 11.3.1 chart |
| preflight | 120 s | Docker, CPU/memory/disk, port 18080, pinned versions — fails fast |
| cluster | 600 s | kind `finops-poc`, node image pinned by digest, host port 18080 |
| images | 300 s | 5 images pulled in parallel and imported as linux/amd64 |
| install | 480 s | metrics-server + VPA recommender + Goldilocks dashboard, `--wait` |
| workloads | 180 s | 3 workloads + load generator, rollout checks, Goldilocks creates VPAs |
| recommendations | 330 s | Polls every 2 s until targets rise above VPA startup floors (300 s cap) |
| export | 60 s | Normalizes VPA status into `results/recommendations.json` |
| overlay | 60 s | Generates strategic-merge patches and a Kustomize overlay |
| policy-generated | 60 s | Conftest must pass on the right-sized manifests |
| summary + report | 40 s | `results/summary.json`, `docs/RESULTS.md` |

`make up` is a no-op when the cluster is healthy and the evidence already exists.
No fixed readiness sleeps: every wait is a 2 s poll with a hard timeout.

## Make targets

| Target | Purpose |
|---|---|
| `make up` | Full environment (idempotent) |
| `make demo` | Offline PR gate + live/fixture recommendations + `RESULTS.md` |
| `make test-offline` | Unit tests, Conftest good/bad, Infracost good/bad, PR demo |
| `make test` | Offline suite + live checks (fixture if no cluster) |
| `make test SCENARIO=policy-bad` | Re-run one scenario |
| `make fast-reset` | Reset app state without recreating the cluster (<30 s) |
| `make status` | Cluster, Goldilocks, VPA state and dashboard URL |
| `make clean` | Delete the kind cluster (keeps `results/` as evidence) |
| `make clean-all` | Delete the cluster and print manual artifact-removal guidance |

Scenarios: `policy-good`, `policy-bad`, `infracost-good`, `infracost-bad`, `pr-good`,
`pr-bad`, `recommendations-fixture`, `recommendations-live`.

## Policy catalogue

| Policy | Rule | Failure example |
|---|---|---|
| Resources required | `resources.rego` | container has no `requests.cpu` / `limits.memory` |
| Limit ratio | `limit_ratio.rego` | `limits.cpu: 500m` vs `requests.cpu: 100m` (5×) |
| Image pinning | `image_tag.rego` | `nginx:latest`, or `busybox` with no tag |
| Cost allocation | `cost_center.rego` | missing `cost-center`, or value not `cc-*` |
| Cost budget | `cost_budget.rego` | monthly increase `>$75` or total `>$600` |

Full intent, severity and remediation: [`docs/POLICIES.md`](docs/POLICIES.md).

## The PR gate

`ci/pr-check.sh bad` exits **1** and writes `results/pr-comment-bad.md`:

```
## FinOps PR gate — ❌ FAIL
| Kubernetes policy | ❌ 9 violation(s) | ...
| InfraCost budget  | ❌ over budget   | +$621.53/mo vs +$75.00/mo allowed
```

`ci/pr-check.sh good` exits **0** and writes `results/pr-comment-good.md`. The GitHub Actions
workflow runs the same offline gate and posts the markdown with `gh pr comment`.

## Versions (all pinned)

| Component | Version |
|---|---|
| kind | 0.33.0 |
| kind node image | `kindest/node:v1.34.11` (digest pinned) |
| helm | 3.19.0 |
| kubectl | 1.34.11 |
| Goldilocks chart | 11.3.1 (app 4.16.3, image 4.16.4) |
| VPA chart | 5.2.0 (recommender 1.7.1) |
| metrics-server chart | 3.14.0 (image 0.9.0) |
| Conftest / OPA | 0.71.1 / Rego v1 |
| Infracost CLI | 0.10.50 (optional real mode) |

## Repository layout

```
cluster/            kind config, Goldilocks values, workloads, vendored chart
policies/           Rego v1: kubernetes/*.rego, infracost/cost_budget.rego, data/budget.json
fixtures/           good/bad K8s YAML, VPA fallback JSON, static prices
terraform/          baseline, pr-bad, pr-good (no apply)
scripts/            bootstrap, preflight, cluster, install, collect, convert, report
ci/pr-check.sh      local PR gate used by the demo and GitHub Actions
tests/unit/         stdlib unittest, no cluster, <60 s
docs/               architecture, policy catalogue, ADRs, RESULTS, interview Q&A
generated/          patches + right-sized manifests + kustomization.yaml
results/            summary.json, recommendations.json, PR comments, timings
```

## Design decisions

- [ADR 0001](docs/adr/0001-kind-wsl2-local-cluster.md) — kind + WSL2 instead of a cloud cluster.
- [ADR 0002](docs/adr/0002-vpa-recommendation-only.md) — VPA recommends, never evicts.
- [ADR 0003](docs/adr/0003-conftest-rego-gate.md) — one policy language for K8s and cost JSON.
- [ADR 0004](docs/adr/0004-offline-infracost.md) — deterministic pricing fixture, optional real key.
- [ADR 0005](docs/adr/0005-cold-start-fixture-fallback.md) — explicit fixture fallback, never a silent hang.

## Known limitations

- VPA is usage-based: a hard CPU limit hides throttled demand. The under-provisioned workload
  can only be raised to what it actually consumed.
- Single-node kind does not exercise scheduling pressure, node autoscaling or bin-packing.
- The offline Infracost model covers the resource subset in `terraform/`.
- 10 s VPA intervals are a POC profile, not a production default.
- Prices are static fixtures; this is a policy and workflow POC, not a billing system.

## Interview preparation

Ten substantive questions and answers about the design, trade-offs and failure modes:
[`docs/INTERVIEW.md`](docs/INTERVIEW.md).

## Evidence

- [`docs/RESULTS.md`](docs/RESULTS.md) — live provenance, before/after, timings, policy matrix.
- `results/summary.json` — machine-readable timings and gate outcomes.
- `results/recommendations.json` — normalized VPA export (live or clearly labelled fixture).
- `results/pr-comment-bad.md`, `results/pr-comment-good.md` — PR gate output.
