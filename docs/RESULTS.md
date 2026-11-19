# Results — shift-left FinOps right-sizing

Generated: 2026-11-19 09:41 UTC

> **Evidence provenance: LIVE.** Recommendations were read from VPA objects in the kind cluster (the same data Goldilocks renders) after the 10-second fast profile warmed up.

## Headline

Request-based monthly reservation cost moves from **$316.08** to **$161.19** — a net **$154.88 reduction per month** (49.0% of the before cost) for the three sample workloads.

The under-provisioned workload deliberately gets **more** expensive: right-sizing is not only cost reduction, it is matching spend to demand and protecting reliability.

## Workloads before and after

| Workload | QoS | Requests before | Applied requests (VPA + 10% buffer) | $/mo before | $/mo after | Δ $/mo |
|---|---|---|---|---:|---:|---:|
| `over-provisioned` | Burstable | 6 / 6Gi | 2650m / 52Mi | $262.80 | $93.30 | -169.50 |
| `under-provisioned` | Burstable | 250m / 64Mi | 650m / 134Mi | $9.31 | $23.92 | +14.61 |
| `right-sized` | Guaranteed | 1250m / 20Mi | 1250m / 20Mi | $43.97 | $43.97 | +0.00 |
| **total** | | | | **$316.08** | **$161.19** | **-154.88** |

The overlay also preserves QoS: Guaranteed workloads keep `limits == requests`; Burstable workloads get limits capped at exactly `2x` requests, which is the policy boundary.

## Timing budgets

| Phase | Seconds | Budget | Status |
|---|---:|---:|---|
| test-unit | 0.44 | 60 | pass |
| policies-offline | 5.80 | 120 | pass |
| infracost-offline | 5.90 | 120 | pass |
| pr-offline | 11.23 | 120 | pass |
| recommendations | 7.41 | 330 | pass |
| export | 5.07 | 60 | pass |
| overlay | 0.21 | 60 | pass |
| policy-generated | 2.90 | 60 | pass |
| summary | 0.13 | 20 | pass |
| report | 0.12 | 20 | pass |
| **total** | **39.21** | cold up 720 / warm demo 900 | inside budget |

No phase exceeded its stated budget. Polling is bounded at 2-second intervals with hard timeouts; there are no fixed readiness sleeps.

## Kubernetes policy gate

| Fixture set | Expected | Observed violations | Verdict |
|---|---|---:|---|
| `fixtures/k8s/good` | pass | 0 | PASS |
| `fixtures/k8s/bad` | fail | 9 | FAIL AS EXPECTED |
| `generated/workloads` | pass | 0 | PASS |

Policy coverage: required requests/limits, `limits <= 2x requests`, no `:latest`/untagged images, required `cost-center` label. See [POLICIES.md](POLICIES.md).

## Terraform / Infracost budget gate

| PR variant | Baseline $/mo | Head $/mo | Δ $/mo | Budget Δ $/mo | Verdict |
|---|---:|---:|---:|---:|---|
| `pr-bad` | $182.11 | $803.64 | +621.53 | 75.00 | blocked as expected |
| `pr-good` | $182.11 | $196.12 | +14.01 | 75.00 | allowed |

Infracost is run in deterministic offline mode: HCL is parsed directly, no `terraform init`, no apply, and no API key. `scripts/infracost_real.sh` is the opt-in path for a free key.

## PR gate demo

- Bad PR exit code: `1` — blocked: `True`
- Fixed PR exit code: `0` — passed: `True`
- Markdown evidence: `results/pr-comment-bad.md`, `results/pr-comment-good.md`

## Scaling and assumptions

- 3 sample workloads, 1 replica each, plus one load-generator pod; this is intentionally the smallest fleet that proves over-, under- and right-sized behavior.
- VPA fast profile: 10s recommendation intervals, 5m CPU / 20Mi memory floors, 300s collection budget.
- Costs use 730 hours/month and a documented `m5.xlarge` split of $0.048/vCPU-hour and $0.012/GiB-hour (`fixtures/pricing/cluster-cost-model.json`).
- Terraform prices are static us-east-1 on-demand fixtures, not a live feed.

## Known limitations

- VPA is usage-based: a hard CPU limit hides throttled demand, so the under-provisioned workload can only be raised to what it actually consumed, not to its true demand.
- The 10s interval is a POC profile; production VPA should use conservative intervals and longer history.
- Single-node kind does not exercise scheduling pressure, node autoscaling or bin-packing.
- The offline Infracost model supports the resource subset used by the three sample stacks.
- No cloud account, Terraform apply or paid API is used anywhere in this POC.

## Reproduce

```bash
make test-offline     # offline policies + cost gate, no cluster
make up               # kind + Goldilocks + VPA + workloads + recommendations
make demo             # PR gate demo + RESULTS.md
make test SCENARIO=policy-bad
make fast-reset       # app-only reset under 30s
make clean
```
