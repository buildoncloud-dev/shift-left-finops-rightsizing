#!/usr/bin/env python3
"""Return 0 only when VPA recommendations have risen above the startup floors."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finops  # noqa: E402

WORKLOADS = {"over-provisioned", "under-provisioned", "right-sized"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--namespace", default="finops-demo")
    parser.add_argument("--min-cpu-millicores", type=float, default=50)
    parser.add_argument("--min-memory-mib", type=float, default=15)
    args = parser.parse_args()

    command = ["kubectl"]
    context = os.environ.get("KUBE_CONTEXT")
    if context:
        command += ["--context", context]
    command += ["get", "vpa", "-n", args.namespace, "-o", "json"]
    payload = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)

    seen = {}
    for item in payload.get("items", []):
        target_name = ((item.get("spec") or {}).get("targetRef") or {}).get("name")
        if target_name not in WORKLOADS:
            continue
        recommendations = ((item.get("status") or {}).get("recommendation") or {}).get("containerRecommendations") or []
        target = (recommendations[0] or {}).get("target") if recommendations else None
        if not target:
            print(f"{target_name}: no target yet")
            return 1
        cpu = finops.parse_cpu(target.get("cpu", "0"))
        memory = finops.parse_memory(target.get("memory", "0"))
        seen[target_name] = (cpu, memory)
        print(f"{target_name}: cpu={cpu:.0f}m memory={memory / 1024**2:.1f}Mi")
        if cpu <= args.min_cpu_millicores or memory <= args.min_memory_mib * 1024**2:
            return 1

    missing = WORKLOADS - set(seen)
    if missing:
        print(f"missing VPAs: {', '.join(sorted(missing))}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
