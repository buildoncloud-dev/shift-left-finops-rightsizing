#!/usr/bin/env python3
"""Write a scenario result file with a stable, machine-readable status."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--status", choices=["pass", "fail", "skipped"], required=True)
    parser.add_argument("--detail", default="")
    args = parser.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": args.name,
        "status": args.status,
        "detail": args.detail,
        "generatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    (RESULTS / f"scenario-{args.name}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"scenario {args.name}: {args.status} {args.detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
