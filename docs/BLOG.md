# Shift-Left FinOps: Failing a Pull Request for Over-Provisioning Before It Costs Money

*Cost controls belong in the pull request, not in the monthly bill review.*

A Terraform PR changes one node group from `t3.medium` to `t3.xlarge`, raises `desired_size` from 2 to 4, moves an RDS instance from `db.t3.micro` to `db.t3.large`, and grows an EBS volume from 50 GB to 200 GB. The diff is small enough to approve between meetings. The monthly bill is not: **+$621.53**.

In the same PR, a Kubernetes Deployment quietly asks for 6 CPUs and 6 GiB while the process inside uses about two cores and 50 MiB. Nobody questions it because the YAML is valid, the pod is Running, and the cost shows up weeks later under someone else's team tag.

This is the gap shift-left FinOps is supposed to close. Not with another dashboard, but with a gate that runs where the decision is made: the pull request.

## The problem with finding cost after merge

Most teams already have the data. They have a cloud bill, a Kubecost or OpenCost dashboard, a Goldilocks page, and a spreadsheet of budget owners. What they do not have is a consequence at the moment a change is proposed.

That produces three predictable failure modes:

1. **Cost review is asynchronous.** The PR merges on Tuesday; the cost appears on the 1st of next month, attributed to a tag that may not exist yet.
2. **Right-sizing lives in another tool.** Goldilocks says "this pod could be smaller" in a UI that nobody opens during code review.
3. **Budgets are policy, but they are not enforced.** "Keep the increase under $75/month" is a sentence in a document, not a failing check.

The fix is not to make engineers read billing dashboards. It is to make the cost consequence part of the diff: a policy result, a markdown comment, and a non-zero exit code.

## The gate, end to end

The POC behind this article runs entirely locally on Windows 11 + WSL2 + Docker + kind. No cloud account, no Terraform apply, no paid API key. The important part is the shape of the pipeline, not the local infrastructure.

```text
Developer opens PR
        |
        +--> Kubernetes policy (Conftest/Rego)
        |      requests/limits, limit ratio, image tag, cost-center
        |
        +--> Terraform cost diff (Infracost-shaped JSON)
        |      baseline vs head, offline pricing fixture
        |
        +--> Budget policy (Rego)
        |      monthly increase <= $75, total <= $600
        |
        +--> Markdown comment on the PR
               PASS -> merge allowed
               FAIL -> merge blocked
```

Two properties make this useful in practice:

- **It is file-based.** The gate reads YAML, Terraform HCL, and JSON. It does not need a live cluster or cloud credentials, so it runs identically on a laptop and in CI.
- **It produces an actionable message.** "monthly cost increase $621.53 exceeds the allowed budget of $75" is a review comment, not a dashboard link.

## The policies are small on purpose

The cost policy is data-driven: the budget lives in `policies/data/budget.json`, so changing the threshold is a reviewed change, not a code edit.

```rego
package main

import rego.v1

deny contains msg if {
	delta := to_number(input.diffTotalMonthlyCost)
	budget := to_number(data.budget.maxMonthlyIncreaseUsd)
	delta > budget
	msg := sprintf("monthly cost increase $%.2f exceeds the allowed budget of $%v", [delta, budget])
}

deny contains msg if {
	total := to_number(input.totalMonthlyCost)
	ceiling := to_number(data.budget.maxTotalMonthlyCostUsd)
	total > ceiling
	msg := sprintf("resulting monthly cost $%.2f exceeds the ceiling of $%v", [total, ceiling])
}
```

The second policy is the one that changes day-to-day Kubernetes review. A limit that is five times the request is not "headroom"; it is a reservation signal that has stopped meaning anything.

```rego
check_cpu_ratio(container) := msg if {
	cpu_request := parse_cpu(container.resources.requests.cpu)
	cpu_limit := parse_cpu(container.resources.limits.cpu)
	cpu_limit > cpu_request * 2
	msg := sprintf(
		"container %q CPU limit %s is more than 2x request %s",
		[container.name, container.resources.limits.cpu, container.resources.requests.cpu],
	)
}
```

The full policy also normalizes CPU to millicores, uses `units.parse_bytes` for memory, handles `initContainers`, and resolves CronJob pod specs through `jobTemplate`. But the design choice is the 2x boundary:

- `1x` would force Guaranteed QoS everywhere and remove burst headroom.
- `2x` keeps the request meaningful while still allowing a service to burst.
- Anything above `2x` is usually over-provisioning wearing a reliability excuse.

## The bad PR and the fixed PR

The demo uses the same repository and two Terraform variants. The "bad" PR is the opening example: bigger instances, more nodes, a larger database, more storage. The "fixed" PR keeps the same application changes but right-sizes the infrastructure.

| Check | Bad PR | Fixed PR |
|---|---|---|
| Kubernetes policy | **9 violations** across 4 categories | passes |
| Monthly cost | $182.11 → **$803.64** | $182.11 → **$196.12** |
| Monthly delta | **+$621.53** | **+$14.01** |
| Budget | +$75/month allowed | +$75/month allowed |
| Result | **blocked, exit 1** | **allowed, exit 0** |

The nine Kubernetes violations are deliberately boring and realistic:

- a container with no CPU or memory requests/limits,
- a CPU limit five times its request and a memory limit four times its request,
- both `nginx:latest` and an untagged `busybox`,
- a Deployment with no `cost-center` label.

The gate writes a markdown comment with the failing messages and the cost breakdown, then exits non-zero. The fixed PR produces the same comment format with a PASS header and a cost delta inside budget. This is the part that changes behavior: the review conversation now starts with evidence, not with "does this look expensive?"

## The other half: right-sizing from real usage

Cost policy on Terraform is only one lens. The Kubernetes side needs a recommendation loop, and that is where Goldilocks and the Vertical Pod Autoscaler come in.

The POC runs a single-node kind cluster with metrics-server, the VPA recommender in recommendation-only mode (`updateMode: Off`), and the Goldilocks dashboard. The VPA updater and admission controller are disabled. Three workloads run side by side:

- **over-provisioned:** 6 CPU / 6 GiB requested, low real usage;
- **under-provisioned:** 250m / 64 MiB requested, CPU-throttled;
- **right-sized:** Guaranteed QoS, usage close to the request.

Recommendations are exported from VPA status (the same data Goldilocks renders) into a stable JSON contract, then converted into a strategic-merge patch and a Kustomize overlay. The converter applies a 10% safety buffer and preserves QoS: Guaranteed workloads keep `limits == requests`; Burstable workloads get limits at exactly `2x` requests. If VPA's target is below the current request, the buffer is never allowed to push the applied request above the current value.

The measured before/after, using request-based reservation cost on a documented `m5.xlarge` split ($0.048/vCPU-hour, $0.012/GiB-hour, 730 hours/month):

| Workload | QoS | Before | After | $/mo before | $/mo after | Delta |
|---|---|---|---:|---:|---:|---:|
| over-provisioned | Burstable | 6 / 6Gi | 2650m / 52Mi | $262.80 | $93.30 | **-$169.50** |
| under-provisioned | Burstable | 250m / 64Mi | 650m / 134Mi | $9.31 | $23.92 | **+$14.61** |
| right-sized | Guaranteed | 1250m / 20Mi | 1250m / 20Mi | $43.97 | $43.97 | **$0.00** |
| **total** | | | | **$316.08** | **$161.19** | **-$154.88** |

That is a **49.0% reduction** in request-based monthly reservation cost, with the caveat that the under-provisioned workload gets *more expensive*. That is not a bug. Right-sizing is not a synonym for "make everything smaller"; it is matching spend to demand. A workload that is throttling should buy more CPU, not celebrate a lower number.

## What Goldilocks and VPA recommendations get wrong

This is the part that most "VPA saved us money" posts skip. Recommendations are a starting point, not a policy decision.

### 1. Usage is not demand

VPA sees consumption, and a hard CPU limit caps consumption. A pod that wants four cores but is limited to 500m looks like a 500m workload. In the POC, the under-provisioned workload asks for 250m and is limited to 500m; VPA targets roughly 587m, not the four cores the process actually wants. The recommendation is an improvement, but it is not the true demand. Throttling metrics (`container_cpu_cfs_throttled_seconds_total`) or latency/queue-depth signals are needed to close that gap.

### 2. The target includes a safety margin

VPA's target is a usage percentile plus a margin (15% by default). If a Guaranteed workload runs at its limit, VPA can recommend *more* than the limit simply because the margin is applied on top of the capped usage. A "right-sized" workload is only right-sized if usage sits below the limit with room to spare. In the POC, the right-sized workload is a small busybox loop sitting on the 20 MiB memory floor; its recommendation is unchanged, but the floor itself is a sign that VPA is not a cost model.

### 3. The cold start is real

A fresh VPA can publish `5m` CPU / `20Mi` memory before it has meaningful history. Those are startup floors, not recommendations. A naive exporter will happily generate a patch that cuts every request to the floor. The POC adds a readiness gate that requires all three targets to rise above the floors before exporting, and a 300-second timeout. If the window expires, it falls back to a committed fixture and labels the evidence `fixture-fallback` rather than pretending the run was live. A recommendation without provenance is worse than no recommendation.

### 4. Bursty workloads break the "one number" model

Percentile-based recommendations smooth over spikes. A service with a steady-state 300m and a 3-second burst to 2 CPUs may be recommended at 600m and then throttle during the burst. HPA, burst capacity, and request/limit asymmetry need a different policy than a single VPA target. The 2x limit policy is a guardrail, not a substitute for workload-specific SLOs.

### 5. It knows nothing about price

VPA recommends CPU and memory. It does not know whether the pod lands on an m5.xlarge, a spot node, or an overpriced GPU node. The POC's dollar figures come from a separate cost model, and the Terraform gate uses a separate pricing fixture. Keeping those lenses separate is deliberate: a workload can be perfectly right-sized on an oversized node group, and a cheap instance can be wasted by a pod requesting six CPUs for 200m of work.

### 6. Goldilocks is a UI, not an enforcement point

Goldilocks is excellent for making VPA recommendations visible. It is not a policy engine and it does not block a merge. The POC uses it as the human-facing view, but the gate is Conftest plus Rego on files. That separation matters: the UI can be down, and the PR check still works.

## What this changes

The point of the gate is not to win an argument with a developer. It is to make the cost consequence visible while the change is still cheap to edit.

- A $621/month PR becomes a comment with the exact delta and the budget line, before merge.
- A 5x limit/request ratio becomes a named violation with the container and both values.
- A missing `cost-center` becomes a merge blocker, so showback does not decay into guesswork.
- A right-sizing recommendation becomes a reviewable patch, not an automatic eviction.

Budgets remain data. Exceptions remain possible, but they require a reviewed change to `budget.json` rather than a quiet merge. The guardrail is firm on the default path and explicit on the exception path.

## Limitations and the production path

This is a POC, and the boundaries are deliberate:

- three workloads, one node, no scheduling pressure or node autoscaling;
- static us-east-1 pricing fixtures, not a live price feed;
- a 10-second VPA interval, which is a demo profile, not a production default;
- an offline Infracost-shaped model that covers the resource subset in the sample stacks;
- no cloud account, Terraform apply, or paid API key anywhere in the demo.

The production path is mostly substitution, not redesign:

1. Replace static prices with a real pricing source; reconcile against the bill.
2. Use long-term Prometheus history and conservative VPA intervals.
3. Scope PR checks to changed files and compare against the target branch.
4. Add admission-time enforcement for the label and image policies.
5. Alert whenever the fixture fallback is used; never let fallback data drive a real decision.
6. Track policy exceptions with an expiry date, so "temporary" does not become permanent.

The thesis holds: a cost control that runs after the bill is a report. A cost control that runs in the pull request is a decision. The difference is not the dashboard. It is the exit code.

---

*Tags: FinOps · Kubernetes · DevOps · Terraform · Platform Engineering*
