#!/usr/bin/env python3
"""Render the markdown PR comment from the offline policy and cost results."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_json(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8") or "{}")


def policy_failures(path: str) -> list[str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8") or "[]")
    messages = []
    for result in payload:
        for failure in result.get("failures") or []:
            messages.append(failure.get("msg", ""))
    return messages


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", required=True)
    parser.add_argument("--policy-json", required=True)
    parser.add_argument("--infracost-json", required=True)
    parser.add_argument("--budget", default=str(ROOT / "policies" / "data" / "budget.json"))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    budget = read_json(args.budget)["budget"]
    diff = read_json(args.infracost_json)
    violations = policy_failures(args.policy_json)
    delta = float(diff["diffTotalMonthlyCost"])
    total = float(diff["totalMonthlyCost"])
    base_total = float(diff["baseTotalMonthlyCost"])

    budget_failed = delta > float(budget["maxMonthlyIncreaseUsd"]) or total > float(budget["maxTotalMonthlyCostUsd"])
    passed = not violations and not budget_failed
    status = "✅ PASS" if passed else "❌ FAIL"

    lines = [
        f"## FinOps PR gate — {status}",
        "",
        f"Variant: `{args.variant}` · Generated: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
        f"| Kubernetes policy (Conftest) | {'❌ ' + str(len(violations)) + ' violation(s)' if violations else '✅ pass'} | requests/limits, 2x ratio, image tag, cost-center |",
        f"| InfraCost budget | {'❌ over budget' if budget_failed else '✅ within budget'} | +${delta:.2f}/mo vs +${float(budget['maxMonthlyIncreaseUsd']):.2f}/mo allowed |",
        f"| Monthly cost | {'⚠️' if total > float(budget['maxTotalMonthlyCostUsd']) else 'ℹ️'} ${base_total:.2f} → ${total:.2f} | ceiling ${float(budget['maxTotalMonthlyCostUsd']):.2f}/mo |",
    ]

    if violations:
        lines += ["", "<details><summary>Policy violations</summary>", ""]
        for message in violations:
            lines.append(f"- {message}")
        lines += ["", "</details>"]

    resources = (diff.get("projects") or [{}])[0].get("breakdown", {}).get("resources", [])
    if resources:
        lines += ["", "<details><summary>Cost breakdown (head)</summary>", "", "| Resource | Monthly |", "|---|---:|"]
        for resource in resources:
            lines.append(f"| `{resource['name']}` | ${float(resource['monthlyCost']):.2f} |")
        lines += ["", "</details>"]

    lines += [
        "",
        "---",
        "_Offline proof: local pricing fixture, no Terraform init/apply, no cloud credentials._",
        "",
    ]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
