# Ten interview questions

## 1. Why run VPA in recommendation-only mode instead of `Auto` or `Recreate`?

Because the deliverable is a **reviewable change**, not an autonomous mutator. `updateMode:
Off` lets the recommender build a target while the existing pods keep their requests; the
converter turns that target into a patch that goes through the same PR policy gate as any
other change. `Auto`/`Recreate` would evict pods and mutate workloads outside review, which
makes the cost gate meaningless and creates a second, invisible deployment path. It also
avoids fighting HPA or a GitOps controller that owns the pod template.

## 2. Guaranteed vs Burstable QoS — what actually changes, and why preserve it?

Kubernetes assigns QoS from requests and limits. Guaranteed requires CPU and memory requests
to equal limits for every container; Burstable is everything between that and BestEffort.
Guaranteed pods are the last to be evicted under node pressure, which matters for latency-
sensitive services. The converter therefore preserves QoS: if the current workload is
Guaranteed, the applied limits stay equal to requests; if it is Burstable, limits are set to
exactly 2× requests. Changing a Guaranteed workload to Burstable as a side effect of a cost
optimization would be an unacceptable reliability regression hidden in a price diff.

## 3. Why `limit <= 2 × request` instead of forcing `limit == request`?

A 1× rule forces Guaranteed QoS everywhere and removes burst headroom. Many services need to
burst above their steady-state request without being permanently reserved for the peak. The
2× boundary is a compromise: the request remains a meaningful capacity signal, but a single
pod cannot claim an unbounded burst budget. It also matches the converter's default Burstable
output, so generated patches sit exactly on the policy boundary rather than accidentally
violating it.

## 4. How do you keep the VPA cold-start problem from making the demo flaky?

Three layers:

1. Compress the feedback loop: 10 s recommender interval, metrics-server at 15 s, stress
   workloads that consume CPU/memory immediately, and low recommendation floors (5m / 20Mi).
2. Poll with a hard 300 s timeout. The first VPA status often contains only the startup
   floors (`5m`/`20Mi`), so the readiness check requires all three targets to rise above
   50m CPU and 15Mi memory — not merely `status.recommendation != null`. The right-sized
   busybox workload legitimately sits on the 20Mi memory floor; CPU is the discriminator.
3. If the window still expires, fall back to a committed fixture with the same schema and
   record `source: fixture-fallback` plus the reason in `results/summary.json` and
   `docs/RESULTS.md`. The pipeline stays green, but the evidence is explicitly labelled.

The important part is the third layer: a fallback that pretends to be live would be worse
than a failed demo.

## 5. Why both VPA/Goldilocks and Infracost? Aren't they the same cost problem?

They answer different questions at different layers:

- **VPA/Goldilocks**: "Is this pod's CPU/memory request matched to observed usage?" It
  optimizes the *reservation* inside a cluster.
- **Infracost**: "What will this Terraform change add to the monthly cloud bill?" It
  optimizes the *infrastructure* being purchased (instance size, node count, RDS class,
  storage).

A workload can be perfectly right-sized and still sit on an oversized node group; conversely,
a cheap instance type can be wasted by a pod requesting 6 CPUs for 0.2 CPU of work. The POC
shows both lenses side by side and keeps their data contracts separate.

## 6. Why parse HCL directly instead of running `terraform plan` and feeding the plan to Infracost?

`terraform plan` needs provider initialisation (network, plugin cache, credentials for some
data sources) and produces a plan whose format can change between provider versions. For a
POC that must run offline in under a minute, that is unnecessary latency and a credential
surface. The sample stacks use a small, explicit resource subset, so `infracost_mock.py`
parses the HCL directly and applies a committed price fixture. The real CLI path remains
available through `scripts/infracost_real.sh` when `INFRACOST_API_KEY` is set. The trade-off
is documented: the mock is not a general-purpose Terraform evaluator and does not resolve
modules, `for_each`, or dynamic blocks.

## 7. How do you keep the policy gate from blocking legitimate changes?

- Budgets are data (`policies/data/budget.json`), so a team can raise the threshold through
  review rather than editing Rego.
- The 2× ratio allows burst; only the extreme outliers fail.
- Bad fixtures are separate from the real manifests, so the gate demonstrates failure without
  making the repo permanently red.
- Digest-pinned images are accepted, so teams can use immutable references even when their
  tag is not semver.
- The cost policy fails on **increase**, not absolute spend alone, so an existing expensive
  stack is not blocked from a small fix. The absolute ceiling is a second, separate guard.

## 8. What is the biggest blind spot of usage-based right-sizing?

Throttling. VPA sees *usage*, and a hard CPU limit caps usage at the limit. A workload that
wants 4 cores but is limited to 500m will look like a 500m workload, so VPA may recommend
only a modest increase. The POC demonstrates this honestly: the under-provisioned workload
has `requests.cpu: 250m` / `limits.cpu: 500m` and VPA targets roughly 587m, not 4 cores. Fixes
include monitoring throttling (`container_cpu_cfs_throttled_seconds_total`), using latency/
queue-depth signals, or setting requests from demand-side SLOs rather than usage alone. This
is exactly why the report says right-sizing is not purely a cost-reduction exercise.

## 9. How would this scale to hundreds of workloads and multiple clusters?

- Keep `results/recommendations.json` as the contract, but produce one file per cluster/
  namespace and aggregate in a warehouse.
- Replace the single `kubectl get vpa` with paginated list calls and a work queue; the
  converter is already pure and idempotent.
- Run the policy gate only on changed paths (`git diff --name-only`) to keep PR latency flat.
- Move from static `m5.xlarge` math to OpenCost/Kubecost allocation data keyed by namespace,
  workload and cost-center label.
- Store VPA history in Prometheus rather than relying on the recommender's in-memory
  checkpoint, especially across restarts.
- Add per-team budget data and a policy bundle (OPA/Conftest) versioned independently.

## 10. What would you change before calling this production-ready?

1. Replace fixture pricing with a real pricing source and reconcile against the actual bill.
2. Use long-term Prometheus history and conservative VPA intervals; remove the 10 s profile.
3. Add admission-time enforcement for the label and image policies (Kyverno/Gatekeeper) so
   the PR gate is not the only line of defense.
4. Scope PR checks to changed files and post a sticky comment with a baseline comparison
   against the target branch.
5. Add namespace quotas and LimitRange defaults so new workloads cannot be born without
   requests/limits.
6. Measure policy false positives and track exceptions with an expiry date.
7. Test failure paths: VPA unavailable, metrics-server down, Infracost API outage. The POC
   has an explicit fixture fallback; production needs an alert when the fallback is used.
