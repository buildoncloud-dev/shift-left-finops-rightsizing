#!/usr/bin/env python3
"""Run one pipeline phase, record duration against its budget, never hide failures."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--note", default="")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("no command supplied", file=sys.stderr)
        return 2

    RESULTS.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    started_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    try:
        returncode = subprocess.run(command, cwd=ROOT).returncode
    except FileNotFoundError as exc:
        print(f"phase {args.name}: command not found: {exc}", file=sys.stderr)
        returncode = 127
    seconds = round(time.monotonic() - started, 2)

    if returncode != 0:
        status = "fail"
    elif seconds > args.budget:
        status = "over-budget"
    else:
        status = "pass"

    record = {
        "name": args.name,
        "seconds": seconds,
        "budgetSeconds": args.budget,
        "status": status,
        "exitCode": returncode,
        "note": args.note,
        "startedAt": started_at,
        "command": command,
    }
    with open(RESULTS / "timings.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")

    icon = {"pass": "PASS", "over-budget": "OVER BUDGET", "fail": "FAIL"}[status]
    print(f"[phase] {args.name}: {seconds:.2f}s / {args.budget}s budget -> {icon}")
    return returncode


if __name__ == "__main__":
    raise SystemExit(main())
