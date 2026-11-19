#!/usr/bin/env python3
"""Offline, deterministic Infracost-shaped cost model for the POC.

It parses the small HCL subset used by terraform/{baseline,pr-bad,pr-good}
without terraform init/apply and without a pricing API key. The real CLI is
wired in scripts/infracost_real.sh for teams that have INFRACOST_API_KEY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRICES_PATH = ROOT / "fixtures" / "pricing" / "aws-prices.json"

RESOURCE_RE = re.compile(r'\bresource\s+"([^"]+)"\s+"([^"]+)"\s*\{')


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def money(value: float) -> str:
    return f"{value:.2f}"


def strip_comments(text: str) -> str:
    out = []
    i = 0
    in_string = False
    while i < len(text):
        char = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if in_string:
            out.append(char)
            if char == '"' and text[i - 1] != "\\":
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == "#" or (char == "/" and nxt == "/"):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        if char == "/" and nxt == "*":
            i += 2
            while i + 1 < len(text) and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(char)
        i += 1
    return "".join(out)


def extract_block(text: str, brace_index: int) -> tuple[str, int]:
    depth = 0
    in_string = False
    i = brace_index
    while i < len(text):
        char = text[i]
        if in_string:
            if char == '"' and text[i - 1] != "\\":
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[brace_index + 1 : i], i + 1
        i += 1
    raise ValueError("unbalanced HCL block")


def first(pattern: str, body: str, default=None):
    match = re.search(pattern, body)
    return match.group(1) if match else default


def quoted_list(pattern: str, body: str) -> list[str]:
    match = re.search(pattern, body)
    if not match:
        return []
    return re.findall(r'"([^"]+)"', match.group(1))


def parse_hcl(path: Path) -> list[dict]:
    files = sorted(path.glob("*.tf")) if path.is_dir() else [path]
    resources = []
    for hcl_file in files:
        text = strip_comments(hcl_file.read_text(encoding="utf-8"))
        for match in RESOURCE_RE.finditer(text):
            resource_type, resource_name = match.group(1), match.group(2)
            body, _ = extract_block(text, match.end() - 1)
            resources.append({"type": resource_type, "name": resource_name, "body": body})
    return resources


def resource_cost(resource: dict, prices: dict) -> tuple[float, float, str]:
    """Return (hourly, monthly, detail)."""
    body = resource["body"]
    rtype = resource["type"]
    count = int(first(r"\bcount\s*=\s*(\d+)", body, "1"))
    hours = float(prices["hoursPerMonth"])

    if rtype == "aws_instance":
        instance_type = first(r'\binstance_type\s*=\s*"([^"]+)"', body)
        hourly = float(prices["instanceHourlyUsd"][instance_type]) * count
        return hourly, hourly * hours, f"{instance_type} x{count}"

    if rtype == "aws_eks_cluster":
        hourly = float(prices["eksClusterHourlyUsd"])
        return hourly, hourly * hours, "EKS control plane"

    if rtype == "aws_eks_node_group":
        instance_types = quoted_list(r"\binstance_types\s*=\s*\[([^\]]*)\]", body)
        instance_type = instance_types[0] if instance_types else "t3.medium"
        desired = int(first(r"\bdesired_size\s*=\s*(\d+)", body, "1"))
        hourly = float(prices["instanceHourlyUsd"][instance_type]) * desired
        return hourly, hourly * hours, f"{instance_type} x{desired}"

    if rtype == "aws_db_instance":
        instance_class = first(r'\binstance_class\s*=\s*"([^"]+)"', body)
        storage = float(first(r"\ballocated_storage\s*=\s*(\d+)", body, "0"))
        hourly = float(prices["rdsHourlyUsd"][instance_class])
        monthly = hourly * hours + storage * float(prices["ebsGbMonthUsd"])
        return monthly / hours, monthly, f"{instance_class} + {storage:g}GB gp3"

    if rtype == "aws_ebs_volume":
        size = float(first(r"\bsize\s*=\s*(\d+)", body, "0"))
        monthly = size * float(prices["ebsGbMonthUsd"])
        return monthly / hours, monthly, f"{size:g}GB gp3"

    return 0.0, 0.0, "unsupported resource (priced at 0)"


def breakdown(path: Path) -> dict:
    prices = json.loads(PRICES_PATH.read_text(encoding="utf-8"))
    resources = []
    total_hourly = total_monthly = 0.0
    for resource in parse_hcl(path):
        hourly, monthly, detail = resource_cost(resource, prices)
        total_hourly += hourly
        total_monthly += monthly
        resources.append(
            {
                "name": f"{resource['type']}.{resource['name']}",
                "resourceType": resource["type"],
                "hourlyCost": money(hourly),
                "monthlyCost": money(monthly),
                "costComponents": [
                    {
                        "name": detail,
                        "hourlyCost": money(hourly),
                        "monthlyCost": money(monthly),
                    }
                ],
            }
        )
    return {
        "version": "0.2",
        "metadata": {"platform": "infracost-mock", "path": str(path), "generatedAt": iso_now()},
        "currency": prices["currency"],
        "projects": [
            {
                "metadata": {"path": str(path)},
                "breakdown": {
                    "resources": resources,
                    "totalHourlyCost": money(total_hourly),
                    "totalMonthlyCost": money(total_monthly),
                },
            }
        ],
        "totalHourlyCost": money(total_hourly),
        "totalMonthlyCost": money(total_monthly),
    }


def diff(base_path: Path, head_path: Path) -> dict:
    base = breakdown(base_path)
    head = breakdown(head_path)
    base_resources = {item["name"]: item for item in base["projects"][0]["breakdown"]["resources"]}
    diff_resources = []
    for item in head["projects"][0]["breakdown"]["resources"]:
        before = float(base_resources.get(item["name"], {}).get("monthlyCost", "0"))
        after = float(item["monthlyCost"])
        diff_resources.append(
            {
                "name": item["name"],
                "resourceType": item["resourceType"],
                "baseMonthlyCost": money(before),
                "headMonthlyCost": money(after),
                "monthlyCost": money(after - before),
            }
        )
    for name, item in base_resources.items():
        if name not in {entry["name"] for entry in head["projects"][0]["breakdown"]["resources"]}:
            diff_resources.append(
                {
                    "name": name,
                    "resourceType": item["resourceType"],
                    "baseMonthlyCost": item["monthlyCost"],
                    "headMonthlyCost": "0.00",
                    "monthlyCost": money(-float(item["monthlyCost"])),
                }
            )
    base_total = float(base["totalMonthlyCost"])
    head_total = float(head["totalMonthlyCost"])
    return {
        "version": "0.2",
        "metadata": {
            "platform": "infracost-mock",
            "basePath": str(base_path),
            "headPath": str(head_path),
            "generatedAt": iso_now(),
        },
        "currency": head["currency"],
        "baseTotalMonthlyCost": money(base_total),
        "headTotalMonthlyCost": money(head_total),
        "totalMonthlyCost": money(head_total),
        "diffTotalMonthlyCost": money(head_total - base_total),
        "projects": [
            {
                "metadata": {"basePath": str(base_path), "headPath": str(head_path)},
                "diff": {
                    "resources": diff_resources,
                    "totalMonthlyCost": money(head_total - base_total),
                },
                "breakdown": head["projects"][0]["breakdown"],
            }
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    breakdown_parser = sub.add_parser("breakdown")
    breakdown_parser.add_argument("--path", required=True)
    breakdown_parser.add_argument("--out", required=True)

    diff_parser = sub.add_parser("diff")
    diff_parser.add_argument("--base", required=True)
    diff_parser.add_argument("--head", required=True)
    diff_parser.add_argument("--out", required=True)

    args = parser.parse_args()
    if args.command == "breakdown":
        payload = breakdown(Path(args.path))
    else:
        payload = diff(Path(args.base), Path(args.head))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.command == "diff":
        print(
            f"base=${payload['baseTotalMonthlyCost']} head=${payload['headTotalMonthlyCost']} "
            f"delta=${payload['diffTotalMonthlyCost']}"
        )
    else:
        print(f"total=${payload['totalMonthlyCost']}/mo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
