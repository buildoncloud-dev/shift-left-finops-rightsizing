#!/usr/bin/env python3
"""Assert the InfraCost budget gate outcome and write a summary."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def failures(path: str) -> list[str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8") or "[]")
    messages = []
    for result in payload:
        for failure in result.get("failures") or []:
            messages.append(failure.get("msg", ""))
    return messages


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diff-json", required=True)
    parser.add_argument("--policy-json", required=True)
    parser.add_argument("--expect", choices=["pass", "fail"], required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--variant", required=True)
    args = parser.parse_args()

    diff = json.loads(Path(args.diff_json).read_text(encoding="utf-8"))
    messages = failures(args.policy_json)
    failed = len(messages) > 0
    if args.expect == "fail" and not failed:
        print("expected the budget policy to fail, but it passed")
        return 1
    if args.expect == "pass" and failed:
        print("expected the budget policy to pass, but it failed:")
        for message in messages:
            print(f"  - {message}")
        return 1

    summary = {
        "variant": args.variant,
        "expectation": args.expect,
        "passed": True,
        "baseMonthlyCostUsd": float(diff["baseTotalMonthlyCost"]),
        "headMonthlyCostUsd": float(diff["headTotalMonthlyCost"]),
        "deltaMonthlyCostUsd": float(diff["diffTotalMonthlyCost"]),
        "violations": messages,
        "artifact": args.diff_json,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(
        f"infra PR {args.variant}: ${summary['baseMonthlyCostUsd']:.2f} -> "
        f"${summary['headMonthlyCostUsd']:.2f}/mo ({summary['deltaMonthlyCostUsd']:+.2f}), "
        f"policy {'failed' if failed else 'passed'} as expected"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
