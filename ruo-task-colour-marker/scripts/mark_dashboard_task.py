#!/usr/bin/env python3
"""Mark a RUO dashboard task with an audit-friendly colour field."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path


DEFAULT_DASHBOARD = Path(
    "/Users/pafi/Documents/RUO Peptides/output/"
    "ruo-team-task-dashboard-2026-06-22/ruo-team-task-dashboard-data.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", default=str(DEFAULT_DASHBOARD))
    parser.add_argument("--task", required=True, help="1-based task number or task id")
    parser.add_argument(
        "--colour",
        required=True,
        choices=("red", "yellow", "green", "grey"),
        help="Traffic-light colour to set",
    )
    parser.add_argument("--reason", required=True, help="Short audit reason")
    parser.add_argument(
        "--evidence",
        action="append",
        default=[],
        help="Evidence/source note; can be passed multiple times",
    )
    parser.add_argument("--updated-by", default="Codex")
    parser.add_argument("--status", help="Optional explicit status update")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def resolve_task(tasks: list[dict], selector: str) -> tuple[int, dict]:
    if selector.isdigit():
        index = int(selector) - 1
        if 0 <= index < len(tasks):
            return index, tasks[index]
        raise SystemExit(f"Task number out of range: {selector}")

    for index, task in enumerate(tasks):
        if task.get("id") == selector:
            return index, task
    raise SystemExit(f"Task id not found: {selector}")


def main() -> int:
    args = parse_args()
    dashboard = Path(args.dashboard)
    with dashboard.open(encoding="utf-8") as fh:
        data = json.load(fh)

    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        raise SystemExit("Dashboard JSON has no tasks array")

    index, task = resolve_task(tasks, args.task)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    task["colour"] = args.colour
    task["colourReason"] = args.reason
    task["colourEvidence"] = args.evidence
    task["colourUpdatedAt"] = now
    task["colourUpdatedBy"] = args.updated_by
    if args.status:
        task["status"] = args.status

    if args.dry_run:
        print(json.dumps(task, indent=2, ensure_ascii=False))
        return 0

    with dashboard.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(
        f"marked task {index + 1} {task.get('id')} "
        f"{task.get('title')!r} as {args.colour}: {args.reason}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
