#!/usr/bin/env python3
"""Validate RUO Supabase mutation audit packets without contacting Supabase."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


MUTATION_SURFACES = {
    "data_row",
    "financial_stock",
    "schema_config",
    "rls_policy",
    "storage",
    "rpc_function",
    "runtime_secret_config",
    "dashboard_sync",
}

MUTATION_OPERATIONS = {
    "insert",
    "update",
    "upsert",
    "delete",
    "migration",
    "config",
    "storage",
    "rpc",
    "rls",
    "runtime_config",
    "dashboard_sync",
}

BASE_REQUIRED = [
    "approval_explicit",
    "approval_source",
    "approval_timestamp",
    "operation",
    "surface",
    "objects",
    "scope",
    "payload_summary",
    "preflight_diff",
    "actor_path",
    "markers",
    "idempotency",
    "rollback",
    "domain_invariants",
    "post_write_verification",
    "artifact_sync",
]

SENSITIVE_PATTERN = re.compile(
    r"(service[_-]?role|anon[_-]?key|api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9._~+/=-]{16,}",
    re.IGNORECASE,
)

ISO_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:.+")


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def collect_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(collect_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(collect_text(v) for v in value)
    return str(value)


def validate_packet(packet: dict[str, Any]) -> dict[str, Any]:
    mode = packet.get("mode")
    if mode == "read_only" or packet.get("operation") == "read_only":
        return {
            "status": "READ_ONLY_NO_AUDIT_REQUIRED",
            "findings": [],
            "summary": "Packet is explicitly read-only; no mutation audit required.",
        }

    findings: list[str] = []

    for field in BASE_REQUIRED:
        if field not in packet or is_blank(packet[field]):
            findings.append(f"missing_or_blank:{field}")

    if packet.get("approval_explicit") is not True:
        findings.append("approval_explicit_must_be_true")

    approval_timestamp = packet.get("approval_timestamp")
    if isinstance(approval_timestamp, str) and not ISO_TIMESTAMP_PATTERN.match(approval_timestamp):
        findings.append("approval_timestamp_must_be_iso_like")

    operation = packet.get("operation")
    if operation and operation not in MUTATION_OPERATIONS:
        findings.append(f"invalid_operation:{operation}")

    surface = packet.get("surface")
    if surface and surface not in MUTATION_SURFACES:
        findings.append(f"invalid_surface:{surface}")

    actor_path = packet.get("actor_path")
    valid_actor_paths = {
        "same_transaction_app_actor",
        "pafi_approved_api_only",
        "narcis_native_actor",
    }
    if actor_path and actor_path not in valid_actor_paths:
        findings.append(f"invalid_actor_path:{actor_path}")

    markers = collect_text(packet.get("markers", ""))
    if "Pafi-authorized" not in markers:
        findings.append("missing_marker:Pafi-authorized")
    if actor_path == "pafi_approved_api_only":
        if "performed_by=API/Pafi agent" not in markers:
            findings.append("missing_marker:performed_by=API/Pafi agent")
        if "API-only Supabase write path approved by Pafi" not in markers:
            findings.append("missing_marker:API-only Supabase write path approved by Pafi")

    scope = packet.get("scope")
    if isinstance(scope, str) and re.search(r"\ball\b|\bevery\b|\bany\b", scope, re.IGNORECASE):
        preflight_diff = packet.get("preflight_diff")
        expected_count = packet.get("expected_count")
        if expected_count is None and isinstance(preflight_diff, dict):
            expected_count = preflight_diff.get("expected_count")
        if expected_count is None:
            findings.append("broad_scope_requires_expected_count")

    if surface == "financial_stock":
        invariants = collect_text(packet.get("domain_invariants", ""))
        required_terms = ["account", "stock", "money"]
        if not any(term in invariants.lower() for term in required_terms):
            findings.append("financial_stock_requires_money_stock_account_invariants")

    if surface in {"schema_config", "rls_policy", "rpc_function", "runtime_secret_config"}:
        rollback = collect_text(packet.get("rollback", ""))
        invariants = collect_text(packet.get("domain_invariants", ""))
        if "compat" not in invariants.lower() and "regression" not in invariants.lower():
            findings.append(f"{surface}_requires_compatibility_or_regression_check")
        if len(rollback.strip()) < 12:
            findings.append(f"{surface}_requires_specific_rollback")

    packet_text = collect_text(packet)
    if SENSITIVE_PATTERN.search(packet_text):
        findings.append("possible_secret_value_in_packet")

    status = "BLOCKED" if findings else "PASS"
    return {
        "status": status,
        "findings": findings,
        "summary": "Mutation packet passed required checks." if status == "PASS" else "Mutation packet is blocked.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="Path to mutation packet JSON")
    args = parser.parse_args()

    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - command-line validator should report parse errors.
        print(json.dumps({"status": "ERROR", "findings": [f"invalid_json:{exc}"]}, indent=2))
        return 2

    if not isinstance(packet, dict):
        print(json.dumps({"status": "ERROR", "findings": ["packet_must_be_json_object"]}, indent=2))
        return 2

    result = validate_packet(packet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] in {"PASS", "READ_ONLY_NO_AUDIT_REQUIRED"} else 1


if __name__ == "__main__":
    sys.exit(main())
