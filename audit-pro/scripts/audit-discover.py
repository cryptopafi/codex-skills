#!/usr/bin/env python3
"""
audit-discover.py — SOL Phase 1 for AUDIT-PRO
Scans procedures, skills, agents, and scripts for audit targets.
Generates a prioritized queue based on: unaudited, changed, lowest-score, oldest-audit.

Usage:
  python3 audit-discover.py              # scan + generate queue (top 10)
  python3 audit-discover.py --all        # scan + generate queue (all)
  python3 audit-discover.py --json       # output as JSON instead of markdown

Part of AUDIT-PRO v1.1.0. Referenced by AUDIT-PRO.md §4 WHEN (auto-discover).
"""

import os
import sys
import json
import hashlib
import time
from pathlib import Path
from datetime import datetime

# --- Config ---
HOME = Path.home()
SKILL_ROOT = Path(os.environ.get("AUDIT_PRO_ROOT", Path(__file__).resolve().parents[1]))
SCAN_PATHS = [
    SKILL_ROOT,
    HOME / ".hermes" / "skills",
    HOME / "hermes-pilot" / "data" / "skills",
]
EXTENSIONS = {".md", ".sh", ".py", ".ts", ".js", ".json"}
EXCLUDE_PATTERNS = {
    "node_modules", ".git", "__pycache__", "benchmark", "output",
    "pending", "history", "sessions", "research", "conversations",
}
MANIFEST_FILE = SKILL_ROOT / "output" / "audit-manifest.json"
QUEUE_FILE = SKILL_ROOT / "output" / "audit-queue.json"
TOP_N = 10


def content_hash(filepath: Path) -> str:
    """SHA256 of file content (first 50KB to avoid huge files)."""
    try:
        data = filepath.read_bytes()[:50000]
        return hashlib.sha256(data).hexdigest()[:16]
    except (OSError, PermissionError):
        return "unreadable"


def should_exclude(path: Path) -> bool:
    """Check if path contains any excluded directory."""
    parts = set(path.parts)
    return bool(parts & EXCLUDE_PATTERNS)


def scan_targets() -> list[dict]:
    """Scan all configured paths for auditable files."""
    targets = []
    seen = set()

    for scan_path in SCAN_PATHS:
        if not scan_path.exists():
            continue
        for filepath in scan_path.rglob("*"):
            if not filepath.is_file():
                continue
            if filepath.suffix not in EXTENSIONS:
                continue
            if should_exclude(filepath):
                continue
            # Skip very small files (<10 lines likely stubs)
            try:
                line_count = sum(1 for _ in filepath.open())
            except (OSError, UnicodeDecodeError):
                continue
            if line_count < 10:
                continue

            abs_path = str(filepath.resolve())
            if abs_path in seen:
                continue
            seen.add(abs_path)

            # Classify type
            if filepath.suffix == ".md" and "SKILL" in filepath.name:
                file_type = "skill"
            elif filepath.suffix == ".md" and filepath.parent.name == "agents":
                file_type = "agent"
            elif filepath.suffix == ".md":
                file_type = "procedure"
            elif filepath.suffix in {".sh", ".py", ".ts", ".js"}:
                file_type = "code"
            elif filepath.suffix == ".json":
                file_type = "config"
            else:
                file_type = "other"

            targets.append({
                "path": abs_path,
                "name": filepath.name,
                "type": file_type,
                "lines": line_count,
                "content_hash": content_hash(filepath),
                "mtime": filepath.stat().st_mtime,
            })

    return targets


def load_manifest() -> dict:
    """Load existing manifest (audit history)."""
    if MANIFEST_FILE.exists():
        try:
            return json.loads(MANIFEST_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return {"targets": {}, "meta": {}}
    return {"targets": {}, "meta": {}}


def save_manifest(manifest: dict):
    """Save manifest atomically."""
    MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, default=str))
    tmp.rename(MANIFEST_FILE)


def compute_priority(target: dict, history: dict | None) -> int:
    """
    Compute weighted priority score (higher = audit sooner).
    Weights per SOL §3 Pas 1:
      - Unaudited: 100
      - Changed since last audit: 80
      - Lowest score (<70): 60 + (70 - score)
      - Oldest audit: 40 + days_since/7
    """
    if history is None:
        return 100  # Never audited

    # Changed since last audit?
    if target["content_hash"] != history.get("last_hash", ""):
        return 80

    # Low score?
    last_score = history.get("last_score", 100)
    if last_score < 70:
        return 60 + (70 - int(last_score))

    # Oldest audit
    last_audit = history.get("last_audit_epoch", 0)
    days_since = (time.time() - last_audit) / 86400
    return max(0, int(40 + days_since / 7))


def generate_queue(targets: list[dict], manifest: dict, top_n: int) -> list[dict]:
    """Generate prioritized audit queue."""
    queue = []
    for t in targets:
        history = manifest["targets"].get(t["path"])
        priority = compute_priority(t, history)
        queue.append({
            **t,
            "priority": priority,
            "last_score": history.get("last_score") if history else None,
            "last_audit": history.get("last_audit") if history else None,
            "status": "changed" if history and t["content_hash"] != history.get("last_hash") else (
                "unaudited" if not history else "scheduled"
            ),
        })

    # Sort by priority descending
    queue.sort(key=lambda x: x["priority"], reverse=True)

    if top_n > 0:
        queue = queue[:top_n]

    return queue


def main():
    show_all = "--all" in sys.argv
    as_json = "--json" in sys.argv
    top_n = 0 if show_all else TOP_N

    # Phase 1: Scan
    targets = scan_targets()

    # Phase 2: Merge with manifest
    manifest = load_manifest()

    # Update manifest with current scan
    for t in targets:
        path = t["path"]
        if path not in manifest["targets"]:
            manifest["targets"][path] = {}
        manifest["targets"][path]["last_hash"] = t["content_hash"]
        manifest["targets"][path]["last_scan"] = datetime.now().isoformat()
        manifest["targets"][path]["lines"] = t["lines"]
        manifest["targets"][path]["type"] = t["type"]

    manifest["meta"]["last_scan"] = datetime.now().isoformat()
    manifest["meta"]["total_targets"] = len(targets)
    save_manifest(manifest)

    # Phase 3: Generate queue
    queue = generate_queue(targets, manifest, top_n)

    # Save queue
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(json.dumps(queue, indent=2, default=str))

    # Output
    if as_json:
        print(json.dumps(queue, indent=2, default=str))
    else:
        unaudited = sum(1 for q in queue if q["status"] == "unaudited")
        changed = sum(1 for q in queue if q["status"] == "changed")
        scheduled = sum(1 for q in queue if q["status"] == "scheduled")

        print(f"AUDIT-PRO Auto-Discover | {len(targets)} targets scanned | queue: {len(queue)}")
        print(f"  Unaudited: {unaudited} | Changed: {changed} | Scheduled: {scheduled}")
        print()
        for i, q in enumerate(queue, 1):
            score_str = f"{q['last_score']}/100" if q['last_score'] else "—"
            print(f"  {i:2}. [{q['priority']:3}] {q['status']:10} {q['type']:10} {q['name']} ({q['lines']}L) score={score_str}")

        print(f"\nManifest: {MANIFEST_FILE}")
        print(f"Queue:    {QUEUE_FILE}")


if __name__ == "__main__":
    main()
