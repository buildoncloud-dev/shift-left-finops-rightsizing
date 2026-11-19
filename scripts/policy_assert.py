#!/usr/bin/env python3
"""Assert Conftest outcomes and write a compact policy summary."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: str) -> list:
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    return json.loads(text)


def failures(payload: list) -> list[str]:
    messages = []
    for result in payload:
        for failure in result.get("failures") or []:
            messages.append(failure.get("msg", ""))
    return messages


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", required=True)
    parser.add_argument("--expect", choices=["good", "bad"], required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--label", default="kubernetes")
    args = parser.parse_args()

    messages = failures(load(args.json))
    if args.expect == "good" and messages:
        print("expected no policy violations, got:")
        for message in messages:
            print(f"  - {message}")
        return 1
    if args.expect == "bad":
        required = {
            "resources": "missing resources",
            "ratio": "more than 2x",
            "image": "tag",
            "label": "cost-center",
        }
        missing = [name for name, needle in required.items() if not any(needle in message for message in messages)]
        if missing:
            print(f"bad fixture did not trigger expected categories: {', '.join(missing)}")
            for message in messages:
                print(f"  - {message}")
            return 1
        print(f"bad fixture produced {len(messages)} violations across all 4 categories")

    summary = {
        "label": args.label,
        "expectation": args.expect,
        "passed": True,
        "violationCount": len(messages),
        "violations": messages,
        "artifact": args.json,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
