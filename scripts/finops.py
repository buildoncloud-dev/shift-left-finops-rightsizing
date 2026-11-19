"""Shared FinOps helpers: Kubernetes quantities, QoS and request-based cost."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

BINARY = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4, "Pi": 1024**5}
DECIMAL = {"k": 1000, "K": 1000, "M": 1000**2, "G": 1000**3, "T": 1000**4, "P": 1000**5}
MEM_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)([A-Za-z]*)$")


def parse_cpu(value) -> float:
    """Return CPU in millicores."""
    if isinstance(value, (int, float)):
        return float(value) * 1000.0
    text = str(value).strip()
    if text.endswith("m"):
        return float(text[:-1])
    return float(text) * 1000.0


def parse_memory(value) -> float:
    """Return memory in bytes."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    match = MEM_RE.match(text)
    if not match:
        raise ValueError(f"unsupported memory quantity: {value!r}")
    number, suffix = match.groups()
    if not suffix:
        return float(number)
    if suffix in BINARY:
        return float(number) * BINARY[suffix]
    if suffix in DECIMAL:
        return float(number) * DECIMAL[suffix]
    raise ValueError(f"unsupported memory suffix: {suffix!r}")


def format_cpu(millicores: float) -> str:
    millicores = max(0.0, float(millicores))
    if abs(millicores - round(millicores)) > 1e-9:
        millicores = math.ceil(millicores)
    millicores = int(round(millicores))
    if millicores % 1000 == 0:
        return str(millicores // 1000)
    return f"{millicores}m"


def format_memory(num_bytes: float) -> str:
    num_bytes = max(0.0, float(num_bytes))
    if num_bytes >= BINARY["Gi"] and num_bytes % BINARY["Gi"] == 0:
        return f"{int(num_bytes // BINARY['Gi'])}Gi"
    if num_bytes >= BINARY["Mi"]:
        return f"{math.ceil(num_bytes / BINARY['Mi'])}Mi"
    return f"{math.ceil(num_bytes / 1024)}Ki"


def resources_dict(cpu_millis: float, mem_bytes: float) -> dict:
    return {"cpu": format_cpu(cpu_millis), "memory": format_memory(mem_bytes)}


def containers_of(pod_spec: dict) -> list:
    return list(pod_spec.get("containers") or []) + list(pod_spec.get("initContainers") or [])


def qos_class(pod_spec: dict) -> str:
    """Kubernetes QoS algorithm for the pod template."""
    containers = pod_spec.get("containers") or []
    if not containers:
        return "Unknown"
    any_resource = False
    guaranteed = True
    for container in containers:
        resources = container.get("resources") or {}
        requests = resources.get("requests") or {}
        limits = resources.get("limits") or {}
        if requests or limits:
            any_resource = True
        if not all(key in requests for key in ("cpu", "memory")):
            guaranteed = False
            continue
        if not all(key in limits for key in ("cpu", "memory")):
            guaranteed = False
            continue
        if parse_cpu(requests["cpu"]) != parse_cpu(limits["cpu"]):
            guaranteed = False
        if parse_memory(requests["memory"]) != parse_memory(limits["memory"]):
            guaranteed = False
    if not any_resource:
        return "BestEffort"
    return "Guaranteed" if guaranteed else "Burstable"


def request_totals(pod_spec: dict) -> tuple[float, float]:
    cpu = 0.0
    memory = 0.0
    for container in pod_spec.get("containers") or []:
        requests = (container.get("resources") or {}).get("requests") or {}
        if "cpu" in requests:
            cpu += parse_cpu(requests["cpu"])
        if "memory" in requests:
            memory += parse_memory(requests["memory"])
    return cpu, memory


def monthly_cost(cpu_millis: float, mem_bytes: float, model: dict) -> float:
    hours = float(model["hoursPerMonth"])
    cpu_hour = float(model["costPerVcpuHour"])
    mem_hour = float(model["costPerGbHour"])
    return (cpu_millis / 1000.0) * cpu_hour * hours + (mem_bytes / BINARY["Gi"]) * mem_hour * hours


def load_json(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: str | Path, payload: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def apply_buffer(cpu_millis: float, mem_bytes: float, buffer: float = 1.10) -> tuple[float, float]:
    """Round up to 10m CPU / 16Mi memory with floors for tiny VPA targets."""
    cpu = max(10.0, math.ceil((cpu_millis * buffer) / 10.0) * 10.0)
    floor_mem = 16 * BINARY["Mi"]
    mem = max(floor_mem, math.ceil((mem_bytes * buffer) / BINARY["Mi"]) * BINARY["Mi"])
    return cpu, mem
