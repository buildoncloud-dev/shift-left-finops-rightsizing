#!/usr/bin/env python3
"""Normalize Goldilocks/VPA recommendations into a stable JSON contract.

Goldilocks is a read-only UI over VPA objects, so the VPA CR status is the
deterministic source of truth. The fallback fixture is committed because a
cold VPA recommender can legitimately need more than the 5 minute budget.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finops  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "finops-demo"
WORKLOADS = ["over-provisioned", "under-provisioned", "right-sized"]
CONTEXT = os.environ.get("KUBE_CONTEXT", "")


def kubectl_json(*args: str) -> dict:
    command = ["kubectl"]
    if CONTEXT:
        command += ["--context", CONTEXT]
    command += list(args)
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def container_resources(container: dict) -> tuple[dict, dict]:
    resources = container.get("resources") or {}
    return resources.get("requests") or {}, resources.get("limits") or {}


def build_live(model: dict) -> dict:
    deployments = kubectl_json("get", "deployments", "-n", NAMESPACE, "-o", "json")
    vpas = kubectl_json("get", "vpa", "-n", NAMESPACE, "-o", "json")

    deploy_by_name = {item["metadata"]["name"]: item for item in deployments.get("items", [])}
    vpa_by_target = {}
    for item in vpas.get("items", []):
        target = ((item.get("spec") or {}).get("targetRef") or {}).get("name")
        if target:
            vpa_by_target[target] = item

    workloads = []
    for name in WORKLOADS:
        deployment = deploy_by_name.get(name)
        if not deployment:
            raise RuntimeError(f"deployment {name} not found in {NAMESPACE}")
        pod_spec = deployment["spec"]["template"]["spec"]
        pod_qos = finops.qos_class(pod_spec)
        vpa = vpa_by_target.get(name)
        if not vpa:
            raise RuntimeError(f"no VPA targets deployment {name}")
        recommendation = (vpa.get("status") or {}).get("recommendation") or {}
        recs = {entry.get("containerName"): entry for entry in recommendation.get("containerRecommendations") or []}

        container_payloads = []
        total_current_cpu = total_current_mem = 0.0
        total_target_cpu = total_target_mem = 0.0
        for container in pod_spec.get("containers") or []:
            requests, limits = container_resources(container)
            entry = recs.get(container.get("name"))
            if not entry or not entry.get("target"):
                raise RuntimeError(f"VPA {vpa['metadata']['name']} has no target for container {container.get('name')}")
            target = entry["target"]
            target_cpu = finops.parse_cpu(target.get("cpu", "0"))
            target_mem = finops.parse_memory(target.get("memory", "0"))
            current_cpu = finops.parse_cpu(requests.get("cpu", "0"))
            current_mem = finops.parse_memory(requests.get("memory", "0"))

            recommended_limits = (
                {"cpu": finops.format_cpu(target_cpu), "memory": finops.format_memory(target_mem)}
                if pod_qos == "Guaranteed"
                else {"cpu": finops.format_cpu(target_cpu * 2), "memory": finops.format_memory(target_mem * 2)}
            )
            recommended_qos = "Guaranteed" if pod_qos == "Guaranteed" else "Burstable"

            container_payloads.append(
                {
                    "name": container.get("name"),
                    "current": {"requests": requests, "limits": limits},
                    "vpa": {
                        "lowerBound": entry.get("lowerBound"),
                        "target": target,
                        "upperBound": entry.get("upperBound"),
                    },
                    "recommended": {
                        "requests": {"cpu": finops.format_cpu(target_cpu), "memory": finops.format_memory(target_mem)},
                        "limits": recommended_limits,
                        "qosClass": recommended_qos,
                    },
                }
            )
            total_current_cpu += current_cpu
            total_current_mem += current_mem
            total_target_cpu += target_cpu
            total_target_mem += target_mem

        current_cost = finops.monthly_cost(total_current_cpu, total_current_mem, model)
        target_cost = finops.monthly_cost(total_target_cpu, total_target_mem, model)
        workloads.append(
            {
                "name": name,
                "kind": "Deployment",
                "vpaName": vpa["metadata"]["name"],
                "qosClass": pod_qos,
                "recommendedQoS": "Guaranteed" if pod_qos == "Guaranteed" else "Burstable",
                "current": finops.resources_dict(total_current_cpu, total_current_mem),
                "target": finops.resources_dict(total_target_cpu, total_target_mem),
                "containers": container_payloads,
                "currentMonthlyCostUsd": round(current_cost, 2),
                "recommendedMonthlyCostUsd": round(target_cost, 2),
                "monthlyDeltaUsd": round(target_cost - current_cost, 2),
            }
        )

    return {
        "schemaVersion": 1,
        "generatedAt": iso_now(),
        "source": "live-vpa",
        "sourceDetail": "VPA CR status.recommendation (the data Goldilocks renders) plus live Deployment specs",
        "namespace": NAMESPACE,
        "costModel": model,
        "workloads": workloads,
    }


def build_fixture(model: dict, reason: str) -> dict:
    fixture_path = ROOT / "fixtures" / "vpa" / "recommendations.json"
    payload = finops.load_json(fixture_path)
    payload["generatedAt"] = iso_now()
    payload["source"] = "fixture-fallback"
    payload["fallbackReason"] = reason
    payload["costModel"] = model
    # Recompute costs so the fixture cannot drift from the cost model.
    for workload in payload["workloads"]:
        current = workload["current"]
        target = workload["target"]
        current_cost = finops.monthly_cost(finops.parse_cpu(current["cpu"]), finops.parse_memory(current["memory"]), model)
        target_cost = finops.monthly_cost(finops.parse_cpu(target["cpu"]), finops.parse_memory(target["memory"]), model)
        workload["currentMonthlyCostUsd"] = round(current_cost, 2)
        workload["recommendedMonthlyCostUsd"] = round(target_cost, 2)
        workload["monthlyDeltaUsd"] = round(target_cost - current_cost, 2)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "results" / "recommendations.json"))
    parser.add_argument("--allow-fixture", action="store_true")
    parser.add_argument("--force-fixture", action="store_true")
    args = parser.parse_args()

    model = finops.load_json(ROOT / "fixtures" / "pricing" / "cluster-cost-model.json")
    ready_path = ROOT / "results" / "recs-ready.json"
    ready = finops.load_json(ready_path) if ready_path.exists() else {"ready": False, "reason": "recommendation waiter did not run"}
    reason = ready.get("reason") or "no live recommendations"

    if args.force_fixture:
        payload = build_fixture(model, "forced fixture mode")
    elif ready.get("ready"):
        try:
            payload = build_live(model)
        except Exception as exc:  # noqa: BLE001 - fallback must survive any live race
            if not args.allow_fixture:
                raise
            payload = build_fixture(model, f"live collection failed: {exc}")
    else:
        if not args.allow_fixture:
            print(f"ERROR: no live recommendations: {reason}", file=sys.stderr)
            return 1
        payload = build_fixture(model, reason)

    finops.write_json(args.out, payload)
    total_current = sum(item["currentMonthlyCostUsd"] for item in payload["workloads"])
    total_target = sum(item["recommendedMonthlyCostUsd"] for item in payload["workloads"])
    print(f"source={payload['source']} workloads={len(payload['workloads'])}")
    print(f"request-based cost: before=${total_current:.2f}/mo after=${total_target:.2f}/mo delta=${total_target - total_current:+.2f}/mo")
    if payload.get("fallbackReason"):
        print(f"fallback reason: {payload['fallbackReason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
