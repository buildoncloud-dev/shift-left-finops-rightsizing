#!/usr/bin/env python3
"""Aggregate phase timings and evidence into results/summary.json."""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def load(name: str):
    for candidate in (RESULTS / name, ROOT / name):
        path = candidate
        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return json.loads(text)
            return None
    return None


def timings() -> list[dict]:
    path = RESULTS / "timings.jsonl"
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records


def scenario_results() -> dict:
    results = {}
    for path in sorted(RESULTS.glob("scenario-*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        results[path.stem.removeprefix("scenario-")] = payload
    return results


def main() -> int:
    phases = timings()
    total = round(sum(item["seconds"] for item in phases), 2)
    over = [item["name"] for item in phases if item["status"] in {"over-budget", "fail"}]

    recommendations = load("recommendations.json") or {}
    generated = load("generated/summary.json") or {}
    summary = {
        "generatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "cluster": {"name": os.environ.get("CLUSTER_NAME", "finops-poc"), "context": os.environ.get("KUBE_CONTEXT", "kind-finops-poc")},
        "recommendations": {
            "source": recommendations.get("source", "not-collected"),
            "fallbackReason": recommendations.get("fallbackReason"),
            "namespace": recommendations.get("namespace"),
            "workloads": len(recommendations.get("workloads", [])),
        },
        "savings": generated.get("totals", {}),
        "timing": {
            "phases": phases,
            "totalSeconds": total,
            "coldUpBudgetSeconds": 720,
            "warmDemoBudgetSeconds": 900,
            "overBudgetPhases": over,
        },
        "policy": {
            "good": load("policy-good-summary.json"),
            "bad": load("policy-bad-summary.json"),
            "generated": load("policy-generated-summary.json"),
        },
        "infracost": {
            "bad": load("infracost-summary-bad.json"),
            "good": load("infracost-summary-good.json"),
        },
        "gates": {"offlinePr": load("offline-pr-gate.json")},
        "scenarios": scenario_results(),
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("")
    print(f"{'phase':<24} {'seconds':>8} {'budget':>8}  status")
    print("-" * 58)
    for item in phases:
        flag = "  <-- over budget" if item["status"] == "over-budget" else ""
        print(f"{item['name']:<24} {item['seconds']:>8.2f} {item['budgetSeconds']:>8}  {item['status']}{flag}")
    print("-" * 58)
    print(f"{'total':<24} {total:>8.2f}  (cold up budget 720s; warm demo budget 900s)")
    if over:
        print(f"ATTENTION: phases needing review: {', '.join(over)}")
    print(f"wrote {RESULTS / 'summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
