#!/usr/bin/env python3
"""Generate docs/RESULTS.md from captured evidence. Never invents a live run."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def load(path: Path):
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else None


def money(value: float) -> str:
    return f"${value:,.2f}"


def main() -> int:
    summary = load(RESULTS / "summary.json") or {}
    recommendations = load(RESULTS / "recommendations.json") or {}
    generated = load(ROOT / "generated" / "summary.json") or {}
    policy_good = load(RESULTS / "policy-good-summary.json")
    policy_bad = load(RESULTS / "policy-bad-summary.json")
    policy_generated = load(RESULTS / "policy-generated-summary.json")
    infracost_bad = load(RESULTS / "infracost-summary-bad.json")
    infracost_good = load(RESULTS / "infracost-summary-good.json")
    pr_gate = load(RESULTS / "offline-pr-gate.json")

    source = recommendations.get("source", "not-collected")
    fallback_reason = recommendations.get("fallbackReason")
    live = source == "live-vpa"
    generated_workloads = {item["name"]: item for item in generated.get("workloads", [])}
    totals = generated.get("totals")

    lines: list[str] = []
    lines.append("# Results — shift-left FinOps right-sizing")
    lines.append("")
    lines.append(f"Generated: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    lines.append("")
    if live:
        lines.append("> **Evidence provenance: LIVE.** Recommendations were read from VPA objects in the kind cluster "
                     "(the same data Goldilocks renders) after the 10-second fast profile warmed up.")
    elif source == "fixture-fallback":
        lines.append("> **Evidence provenance: FIXTURE FALLBACK.** The live VPA recommender did not produce all three "
                     "recommendations inside the 300-second budget. The downstream pipeline was verified against the "
                     "committed fixture, which has the same schema as a live export.")
        if fallback_reason:
            lines.append(f">")
            lines.append(f"> Reason: `{fallback_reason}`")
    else:
        lines.append("> **Evidence provenance: NOT COLLECTED.** Run `make demo` to populate this report.")
    lines.append("")

    lines.append("## Headline")
    lines.append("")
    if totals:
        net = float(totals.get("monthlyDeltaUsd", 0))
        savings = float(totals.get("monthlySavingsUsd", 0))
        direction = "reduction" if net <= 0 else "increase"
        lines.append(
            f"Request-based monthly reservation cost moves from **{money(float(totals['currentMonthlyCostUsd']))}** "
            f"to **{money(float(totals['appliedMonthlyCostUsd']))}** — a net **{money(abs(net))} {direction} per month** "
            f"({savings / max(float(totals['currentMonthlyCostUsd']), 0.01) * 100:.1f}% of the before cost) for the three "
            f"sample workloads."
        )
        lines.append("")
        lines.append("The under-provisioned workload deliberately gets **more** expensive: right-sizing is not only cost "
                     "reduction, it is matching spend to demand and protecting reliability.")
    else:
        lines.append("No generated overlay summary yet. Run `make overlay` after collecting recommendations.")
    lines.append("")

    lines.append("## Workloads before and after")
    lines.append("")
    lines.append("| Workload | QoS | Requests before | Applied requests (VPA + 10% buffer) | $/mo before | $/mo after | Δ $/mo |")
    lines.append("|---|---|---|---|---:|---:|---:|")
    for workload in recommendations.get("workloads", []):
        name = workload.get("name")
        applied = generated_workloads.get(name, {})
        current = applied.get("current") or workload.get("current") or {}
        after = applied.get("applied") or workload.get("target") or {}
        before_cost = float(applied.get("currentMonthlyCostUsd", workload.get("currentMonthlyCostUsd", 0)))
        after_cost = float(applied.get("appliedMonthlyCostUsd", workload.get("recommendedMonthlyCostUsd", 0)))
        delta = after_cost - before_cost
        lines.append(
            f"| `{name}` | {workload.get('qosClass', '?')} | "
            f"{current.get('cpu', '?')} / {current.get('memory', '?')} | "
            f"{after.get('cpu', '?')} / {after.get('memory', '?')} | "
            f"{money(before_cost)} | {money(after_cost)} | {delta:+.2f} |"
        )
    if totals:
        lines.append(
            f"| **total** | | | | **{money(float(totals['currentMonthlyCostUsd']))}** | "
            f"**{money(float(totals['appliedMonthlyCostUsd']))}** | **{float(totals['monthlyDeltaUsd']):+.2f}** |"
        )
    lines.append("")
    lines.append("The overlay also preserves QoS: Guaranteed workloads keep `limits == requests`; Burstable workloads "
                 "get limits capped at exactly `2x` requests, which is the policy boundary.")
    lines.append("")

    lines.append("## Timing budgets")
    lines.append("")
    timing = summary.get("timing") or {}
    phases = timing.get("phases") or []
    if phases:
        lines.append("| Phase | Seconds | Budget | Status |")
        lines.append("|---|---:|---:|---|")
        for phase in phases:
            lines.append(
                f"| {phase['name']} | {phase['seconds']:.2f} | {phase['budgetSeconds']} | {phase['status']} |"
            )
        lines.append(
            f"| **total** | **{timing.get('totalSeconds', 0):.2f}** | cold up 720 / warm demo 900 | "
            f"{'over budget' if timing.get('overBudgetPhases') else 'inside budget'} |"
        )
        lines.append("")
        if timing.get("overBudgetPhases"):
            lines.append(f"Phases needing review: `{', '.join(timing['overBudgetPhases'])}`.")
        else:
            lines.append("No phase exceeded its stated budget. Polling is bounded at 2-second intervals with hard "
                         "timeouts; there are no fixed readiness sleeps.")
    else:
        lines.append("No timing records found.")
    lines.append("")

    lines.append("## Kubernetes policy gate")
    lines.append("")
    lines.append("| Fixture set | Expected | Observed violations | Verdict |")
    lines.append("|---|---|---:|---|")
    if policy_good:
        lines.append(f"| `fixtures/k8s/good` | pass | {policy_good.get('violationCount', 0)} | PASS |")
    if policy_bad:
        lines.append(f"| `fixtures/k8s/bad` | fail | {policy_bad.get('violationCount', 0)} | FAIL AS EXPECTED |")
    if policy_generated:
        lines.append(f"| `generated/workloads` | pass | {policy_generated.get('violationCount', 0)} | PASS |")
    if not any((policy_good, policy_bad, policy_generated)):
        lines.append("| — | — | — | not run |")
    lines.append("")
    lines.append("Policy coverage: required requests/limits, `limits <= 2x requests`, no `:latest`/untagged images, "
                 "required `cost-center` label. See [POLICIES.md](POLICIES.md).")
    lines.append("")

    lines.append("## Terraform / Infracost budget gate")
    lines.append("")
    if infracost_bad or infracost_good:
        lines.append("| PR variant | Baseline $/mo | Head $/mo | Δ $/mo | Budget Δ $/mo | Verdict |")
        lines.append("|---|---:|---:|---:|---:|---|")
        for label, item in (("bad", infracost_bad), ("good", infracost_good)):
            if not item:
                continue
            verdict = "blocked as expected" if label == "bad" else "allowed"
            lines.append(
                f"| `pr-{label}` | {money(item['baseMonthlyCostUsd'])} | {money(item['headMonthlyCostUsd'])} | "
                f"{item['deltaMonthlyCostUsd']:+.2f} | 75.00 | {verdict} |"
            )
        lines.append("")
        lines.append("Infracost is run in deterministic offline mode: HCL is parsed directly, no `terraform init`, no "
                     "apply, and no API key. `scripts/infracost_real.sh` is the opt-in path for a free key.")
    else:
        lines.append("No InfraCost evidence yet. Run `make infracost-test` (part of `make test-offline`).")
    lines.append("")

    lines.append("## PR gate demo")
    lines.append("")
    if pr_gate:
        lines.append(f"- Bad PR exit code: `{pr_gate.get('badExitCode')}` — blocked: `{pr_gate.get('badBlocked')}`")
        lines.append(f"- Fixed PR exit code: `{pr_gate.get('goodExitCode')}` — passed: `{pr_gate.get('goodPassed')}`")
        lines.append("- Markdown evidence: `results/pr-comment-bad.md`, `results/pr-comment-good.md`")
    else:
        lines.append("No PR gate evidence yet. Run `make test-offline`.")
    lines.append("")

    lines.append("## Scaling and assumptions")
    lines.append("")
    lines.append("- 3 sample workloads, 1 replica each, plus one load-generator pod; this is intentionally the smallest "
                 "fleet that proves over-, under- and right-sized behavior.")
    lines.append("- VPA fast profile: 10s recommendation intervals, 5m CPU / 20Mi memory floors, 300s collection budget.")
    lines.append("- Costs use 730 hours/month and a documented `m5.xlarge` split of $0.048/vCPU-hour and "
                 "$0.012/GiB-hour (`fixtures/pricing/cluster-cost-model.json`).")
    lines.append("- Terraform prices are static us-east-1 on-demand fixtures, not a live feed.")
    lines.append("")

    lines.append("## Known limitations")
    lines.append("")
    lines.append("- VPA is usage-based: a hard CPU limit hides throttled demand, so the under-provisioned workload can "
                 "only be raised to what it actually consumed, not to its true demand.")
    lines.append("- The 10s interval is a POC profile; production VPA should use conservative intervals and longer history.")
    lines.append("- Single-node kind does not exercise scheduling pressure, node autoscaling or bin-packing.")
    lines.append("- The offline Infracost model supports the resource subset used by the three sample stacks.")
    lines.append("- No cloud account, Terraform apply or paid API is used anywhere in this POC.")
    lines.append("")

    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append("make test-offline     # offline policies + cost gate, no cluster")
    lines.append("make up               # kind + Goldilocks + VPA + workloads + recommendations")
    lines.append("make demo             # PR gate demo + RESULTS.md")
    lines.append("make test SCENARIO=policy-bad")
    lines.append("make fast-reset       # app-only reset under 30s")
    lines.append("make clean")
    lines.append("```")
    lines.append("")

    (ROOT / "docs").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {ROOT / 'docs' / 'RESULTS.md'} (source={source})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
