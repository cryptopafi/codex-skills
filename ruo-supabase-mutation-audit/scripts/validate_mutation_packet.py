#!/usr/bin/env python3
"""Validate Hermes RUO Supabase instruction sets without contacting Supabase."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "hermes-supabase-instruction.v1"
EXECUTION_OWNER = "Hermes-main"
EXECUTOR = "hermes"
EXECUTOR_PROFILE = "default"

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

BASE_REQUIRED = (
    "contract_version",
    "instruction_set_id",
    "execution_owner",
    "executor",
    "executor_profile",
    "codex_direct_write_forbidden",
    "approval_explicit",
    "approval_source",
    "approval_timestamp",
    "operation",
    "surface",
    "objects",
    "scope",
    "expected_count",
    "payload_summary",
    "mutation_steps",
    "preflight_diff",
    "required_markers",
    "idempotency",
    "rollback",
    "domain_invariants",
    "post_write_verification",
    "artifact_sync",
    "return_contract",
)

STEP_REQUIRED = ("object", "operation", "scope", "values_summary")
RETURN_REQUIRED = (
    "status",
    "affected_count",
    "post_write_readback",
    "domain_invariant_results",
    "exceptions",
)

SENSITIVE_PATTERN = re.compile(
    r"(service[_-]?role|anon[_-]?key|api[_-]?key|secret|token|password)"
    r"\s*[:=]\s*['\"]?[A-Za-z0-9._~+/=-]{16,}",
    re.IGNORECASE,
)
ISO_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:.+")
INSTRUCTION_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")

LEGACY_DIRECT_WRITE_PATTERNS = {
    "legacy_codex_api_actor_path": re.compile(r"\bpafi_approved_api_only\b", re.IGNORECASE),
    "legacy_codex_performer_marker": re.compile(
        r"performed_by=API/Pafi agent", re.IGNORECASE
    ),
    "legacy_codex_api_only_marker": re.compile(
        r"API-only Supabase write path approved by Pafi", re.IGNORECASE
    ),
}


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
        return " ".join(f"{key} {collect_text(item)}" for key, item in value.items())
    if isinstance(value, list):
        return " ".join(collect_text(item) for item in value)
    return str(value)


def validate_steps(
    steps: Any, declared_objects: Any, findings: list[str]
) -> None:
    if not isinstance(steps, list) or not steps:
        findings.append("mutation_steps_must_be_non_empty_list")
        return

    object_names = {
        str(item).strip() for item in declared_objects
    } if isinstance(declared_objects, list) else set()

    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            findings.append(f"mutation_step_{index}_must_be_object")
            continue
        for field in STEP_REQUIRED:
            if field not in step or is_blank(step[field]):
                findings.append(f"mutation_step_{index}_missing_or_blank:{field}")
        operation = step.get("operation")
        if operation and operation not in MUTATION_OPERATIONS:
            findings.append(f"mutation_step_{index}_invalid_operation:{operation}")
        target = str(step.get("object", "")).strip()
        if object_names and target and target not in object_names:
            findings.append(f"mutation_step_{index}_undeclared_object:{target}")


def validate_return_contract(value: Any, findings: list[str]) -> None:
    text = collect_text(value).lower()
    for field in RETURN_REQUIRED:
        if field.lower() not in text:
            findings.append(f"return_contract_missing:{field}")


def validate_packet(packet: dict[str, Any]) -> dict[str, Any]:
    mode = packet.get("mode")
    operation = packet.get("operation")
    if mode == "read_only" or operation == "read_only":
        contradictory_fields = {
            "mutation_steps",
            "executor",
            "execution_owner",
            "required_markers",
            "rollback",
        }
        contradictions = sorted(
            field for field in contradictory_fields if not is_blank(packet.get(field))
        )
        if operation not in {None, "read_only"}:
            contradictions.append(f"operation:{operation}")
        if contradictions:
            return {
                "status": "BLOCKED",
                "findings": [
                    "read_only_packet_contains_mutation_intent:"
                    + ",".join(contradictions)
                ],
                "summary": "Read-only packet is contradictory. No handoff or execution is authorized.",
            }
        return {
            "status": "READ_ONLY_NO_HANDOFF_REQUIRED",
            "findings": [],
            "summary": "Packet is explicitly read-only; no Hermes mutation handoff is required.",
        }

    findings: list[str] = []

    for field in BASE_REQUIRED:
        if field not in packet or is_blank(packet[field]):
            findings.append(f"missing_or_blank:{field}")

    if packet.get("contract_version") != CONTRACT_VERSION:
        findings.append(f"contract_version_must_be:{CONTRACT_VERSION}")
    instruction_set_id = packet.get("instruction_set_id")
    if isinstance(instruction_set_id, str) and not INSTRUCTION_ID_PATTERN.fullmatch(
        instruction_set_id
    ):
        findings.append("instruction_set_id_invalid")
    if packet.get("execution_owner") != EXECUTION_OWNER:
        findings.append(f"execution_owner_must_be:{EXECUTION_OWNER}")
    if packet.get("executor") != EXECUTOR:
        findings.append(f"executor_must_be:{EXECUTOR}")
    if packet.get("executor_profile") != EXECUTOR_PROFILE:
        findings.append(f"executor_profile_must_be:{EXECUTOR_PROFILE}")
    if packet.get("codex_direct_write_forbidden") is not True:
        findings.append("codex_direct_write_forbidden_must_be_true")

    approval_explicit = packet.get("approval_explicit")
    if not isinstance(approval_explicit, bool):
        findings.append("approval_explicit_must_be_boolean")

    approval_timestamp = packet.get("approval_timestamp")
    if isinstance(approval_timestamp, str) and not ISO_TIMESTAMP_PATTERN.match(
        approval_timestamp
    ):
        findings.append("approval_timestamp_must_be_iso_like")

    if operation and operation not in MUTATION_OPERATIONS:
        findings.append(f"invalid_operation:{operation}")

    surface = packet.get("surface")
    if surface and surface not in MUTATION_SURFACES:
        findings.append(f"invalid_surface:{surface}")

    expected_count = packet.get("expected_count")
    if not isinstance(expected_count, int) or isinstance(expected_count, bool) or expected_count < 0:
        findings.append("expected_count_must_be_non_negative_integer")

    validate_steps(packet.get("mutation_steps"), packet.get("objects"), findings)
    validate_return_contract(packet.get("return_contract"), findings)

    markers = collect_text(packet.get("required_markers", ""))
    if "Pafi-authorized" not in markers:
        findings.append("missing_required_marker:Pafi-authorized")
    if "hermes" not in markers.lower():
        findings.append("missing_required_marker:Hermes_owner_attribution")

    if "actor_path" in packet:
        findings.append("legacy_actor_path_field_forbidden")

    packet_text = collect_text(packet)
    for finding, pattern in LEGACY_DIRECT_WRITE_PATTERNS.items():
        if pattern.search(packet_text):
            findings.append(finding)

    if surface == "financial_stock":
        invariants = collect_text(packet.get("domain_invariants", "")).lower()
        required_terms = ("money", "cash", "account", "stock", "inventory", "treasury", "balance")
        if not any(term in invariants for term in required_terms):
            findings.append("financial_stock_requires_money_stock_account_invariants")

    if surface in {"schema_config", "rls_policy", "rpc_function", "runtime_secret_config"}:
        rollback = collect_text(packet.get("rollback", ""))
        invariants = collect_text(packet.get("domain_invariants", "")).lower()
        if "compat" not in invariants and "regression" not in invariants:
            findings.append(f"{surface}_requires_compatibility_or_regression_check")
        if len(rollback.strip()) < 12:
            findings.append(f"{surface}_requires_specific_rollback")

    if SENSITIVE_PATTERN.search(packet_text):
        findings.append("possible_secret_value_in_packet")

    if findings:
        status = "BLOCKED"
        summary = "Hermes instruction set is blocked. No execution is authorized."
    elif approval_explicit is False:
        status = "DRAFT_AWAITING_PAFI_APPROVAL"
        summary = "Instruction set is structurally complete but not executable without exact Pafi approval."
    else:
        status = "HANDOFF_READY"
        summary = "Instruction set is ready for Hermes-main/default. The preparing agent remains read-only."

    return {"status": status, "findings": findings, "summary": summary}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="Path to Hermes instruction-set JSON")
    args = parser.parse_args()

    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - CLI must report parse/read failures.
        print(json.dumps({"status": "ERROR", "findings": [f"invalid_json:{exc}"]}, indent=2))
        return 2

    if not isinstance(packet, dict):
        print(json.dumps({"status": "ERROR", "findings": ["packet_must_be_json_object"]}, indent=2))
        return 2

    result = validate_packet(packet)
    print(json.dumps(result, indent=2, sort_keys=True))
    allowed = {
        "HANDOFF_READY",
        "DRAFT_AWAITING_PAFI_APPROVAL",
        "READ_ONLY_NO_HANDOFF_REQUIRED",
    }
    return 0 if result["status"] in allowed else 1


if __name__ == "__main__":
    sys.exit(main())
