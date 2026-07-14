#!/usr/bin/env python3
"""Regression tests for the Hermes Supabase instruction-set validator."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
VALIDATOR = ROOT / "scripts" / "validate_mutation_packet.py"

SPEC = importlib.util.spec_from_file_location("validate_mutation_packet", VALIDATOR)
if SPEC is None or SPEC.loader is None:  # pragma: no cover - import setup failure.
    raise RuntimeError(f"Cannot load validator from {VALIDATOR}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class ValidateMutationPacketTests(unittest.TestCase):
    def assert_status(self, fixture: str, expected: str) -> None:
        result = MODULE.validate_packet(load_fixture(fixture))
        self.assertEqual(result["status"], expected, result)

    def test_approved_hermes_row_handoff_is_ready(self) -> None:
        self.assert_status("approved_row_mutation.json", "HANDOFF_READY")

    def test_schema_handoff_is_ready_with_compatibility_checks(self) -> None:
        self.assert_status("config_schema_mutation.json", "HANDOFF_READY")

    def test_read_only_packet_needs_no_handoff(self) -> None:
        self.assert_status("read_only_bypass.json", "READ_ONLY_NO_HANDOFF_REQUIRED")

    def test_read_only_label_cannot_hide_mutation_intent(self) -> None:
        packet = load_fixture("approved_row_mutation.json")
        packet["mode"] = "read_only"
        result = MODULE.validate_packet(packet)
        self.assertEqual(result["status"], "BLOCKED", result)
        self.assertTrue(
            any(
                finding.startswith("read_only_packet_contains_mutation_intent:")
                for finding in result["findings"]
            )
        )

    def test_structurally_complete_unapproved_packet_remains_draft(self) -> None:
        self.assert_status("draft_awaiting_approval.json", "DRAFT_AWAITING_PAFI_APPROVAL")

    def test_missing_approval_fields_are_blocked(self) -> None:
        self.assert_status("blocked_missing_auth.json", "BLOCKED")

    def test_financial_stock_without_invariants_is_blocked(self) -> None:
        self.assert_status("financial_stock_missing_invariants.json", "BLOCKED")

    def test_direct_codex_executor_is_blocked(self) -> None:
        result = MODULE.validate_packet(load_fixture("direct_codex_executor.json"))
        self.assertEqual(result["status"], "BLOCKED", result)
        self.assertIn("executor_must_be:hermes", result["findings"])
        self.assertIn(
            "codex_direct_write_forbidden_must_be_true", result["findings"]
        )

    def test_legacy_api_only_marker_is_blocked(self) -> None:
        packet = load_fixture("approved_row_mutation.json")
        packet["required_markers"].append(
            "API-only Supabase write path approved by Pafi"
        )
        result = MODULE.validate_packet(packet)
        self.assertEqual(result["status"], "BLOCKED", result)
        self.assertIn("legacy_codex_api_only_marker", result["findings"])


if __name__ == "__main__":
    unittest.main()
