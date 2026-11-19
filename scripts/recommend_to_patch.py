#!/usr/bin/env python3
"""Turn VPA recommendations into a strategic-merge patch and a Kustomize overlay."""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finops  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WORKLOAD_DIR = ROOT / "cluster" / "manifests" / "workloads"
GENERATED = ROOT / "generated"


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def container_by_name(pod_spec: dict, name: str) -> dict:
    for container in pod_spec.get("containers") or []:
        if container.get("name") == name:
            return container
    raise KeyError(f"container {name!r} not found in pod spec")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recommendations", default=str(ROOT / "results" / "recommendations.json"))
    parser.add_argument("--buffer", type=float, default=1.10)
    args = parser.parse_args()

    data = finops.load_json(args.recommendations)
    model = data.get("costModel") or finops.load_json(ROOT / "fixtures" / "pricing" / "cluster-cost-model.json")

    patches_dir = GENERATED / "patches"
    workloads_dir = GENERATED / "workloads"
    patches_dir.mkdir(parents=True, exist_ok=True)
    workloads_dir.mkdir(parents=True, exist_ok=True)

    resources_for_kustomize = []
    summary_workloads = []
    total_current = total_applied = 0.0
    total_current_cpu = total_current_mem = total_applied_cpu = total_applied_mem = 0.0

    for workload in data["workloads"]:
        name = workload["name"]
        source_path = WORKLOAD_DIR / f"{name}.yaml"
        document = yaml.safe_load(source_path.read_text(encoding="utf-8"))
        pod_spec = document["spec"]["template"]["spec"]
        patch_containers = []

        current_cpu, current_mem = finops.request_totals(pod_spec)
        applied_cpu = applied_mem = 0.0

        for container_rec in workload["containers"]:
            container_name = container_rec["name"]
            target = container_rec["vpa"]["target"]
            container = container_by_name(pod_spec, container_name)
            current_resources = container.get("resources") or {}
            current_requests = current_resources.get("requests") or {}
            target_cpu = finops.parse_cpu(target["cpu"])
            target_mem = finops.parse_memory(target["memory"])
            buffered_cpu, buffered_mem = finops.apply_buffer(
                target_cpu, target_mem, args.buffer
            )
            # If VPA says the workload is already above target, never suggest a
            # larger request just because of the safety buffer.
            if "cpu" in current_requests and target_cpu <= finops.parse_cpu(current_requests["cpu"]):
                buffered_cpu = min(buffered_cpu, finops.parse_cpu(current_requests["cpu"]))
            if "memory" in current_requests and target_mem <= finops.parse_memory(current_requests["memory"]):
                buffered_mem = min(buffered_mem, finops.parse_memory(current_requests["memory"]))
            if workload.get("qosClass") == "Guaranteed":
                limit_cpu, limit_mem = buffered_cpu, buffered_mem
            else:
                limit_cpu, limit_mem = buffered_cpu * 2, buffered_mem * 2

            resources = {
                "requests": finops.resources_dict(buffered_cpu, buffered_mem),
                "limits": finops.resources_dict(limit_cpu, limit_mem),
            }
            container["resources"] = copy.deepcopy(resources)
            patch_containers.append({"name": container_name, "resources": copy.deepcopy(resources)})
            applied_cpu += buffered_cpu
            applied_mem += buffered_mem

        patch = {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": name},
            "spec": {"template": {"spec": {"containers": patch_containers}}},
        }
        patch_path = patches_dir / f"{name}.yaml"
        patch_path.write_text(yaml.safe_dump(patch, sort_keys=False), encoding="utf-8")

        manifest_path = workloads_dir / f"{name}.yaml"
        manifest_path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
        resources_for_kustomize.append(f"workloads/{name}.yaml")

        current_cost = finops.monthly_cost(current_cpu, current_mem, model)
        applied_cost = finops.monthly_cost(applied_cpu, applied_mem, model)
        total_current += current_cost
        total_applied += applied_cost
        total_current_cpu += current_cpu
        total_current_mem += current_mem
        total_applied_cpu += applied_cpu
        total_applied_mem += applied_mem

        summary_workloads.append(
            {
                "name": name,
                "qosClass": workload.get("qosClass"),
                "current": finops.resources_dict(current_cpu, current_mem),
                "target": workload.get("target"),
                "applied": finops.resources_dict(applied_cpu, applied_mem),
                "currentMonthlyCostUsd": round(current_cost, 2),
                "appliedMonthlyCostUsd": round(applied_cost, 2),
                "monthlyDeltaUsd": round(applied_cost - current_cost, 2),
                "patch": str(patch_path.relative_to(ROOT)),
                "manifest": str(manifest_path.relative_to(ROOT)),
            }
        )

    kustomization = {
        "apiVersion": "kustomize.config.k8s.io/v1beta1",
        "kind": "Kustomization",
        "resources": resources_for_kustomize,
    }
    (GENERATED / "kustomization.yaml").write_text(yaml.safe_dump(kustomization, sort_keys=False), encoding="utf-8")

    summary = {
        "generatedAt": iso_now(),
        "source": data.get("source"),
        "buffer": args.buffer,
        "workloads": summary_workloads,
        "totals": {
            "current": finops.resources_dict(total_current_cpu, total_current_mem),
            "applied": finops.resources_dict(total_applied_cpu, total_applied_mem),
            "currentMonthlyCostUsd": round(total_current, 2),
            "appliedMonthlyCostUsd": round(total_applied, 2),
            "monthlyDeltaUsd": round(total_applied - total_current, 2),
            "monthlySavingsUsd": round(total_current - total_applied, 2),
        },
    }
    finops.write_json(GENERATED / "summary.json", summary)

    print(f"wrote {len(summary_workloads)} patches and manifests under {GENERATED}")
    print(
        f"applied request-based cost: before=${total_current:.2f}/mo after=${total_applied:.2f}/mo "
        f"savings=${total_current - total_applied:.2f}/mo"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
