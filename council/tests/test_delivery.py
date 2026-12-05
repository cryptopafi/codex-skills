"""Run the ledger and budget checks with fake I/O and verify delivery opt-in."""
from unittest.mock import patch

import pytest

from lib import cost_meter, ledger, reporter


@pytest.mark.parametrize("enabled", [False, True])
def test_explicit_verdict_and_budget_delivery(enabled, tmp_path, monkeypatch):
    monkeypatch.delenv("COUNCIL_TELEGRAM_ENABLED", raising=False)
    if enabled:
        monkeypatch.setenv("COUNCIL_TELEGRAM_ENABLED", "1")
    monkeypatch.setenv("COUNCIL_REPORTER_ENABLED", "0")
    monkeypatch.setattr(ledger, "_COUNCIL_BASE", tmp_path)
    with patch.object(ledger, "_send_telegram", return_value=(True, None)) as telegram, \
         patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network access")), \
         patch.object(ledger.vk, "emit"):
        result = ledger.write_ledger(task_id="unit", council_task_id="unit", brief_xml="<brief/>",
            advisor_results=[{"advisor": key} for key in ("A", "B", "C")], anonymized=[], shuffle_map={}, seed=1, reconciler_result={"tier": "PASS"},
            debate_result=None, cost_meter_total=0)
    assert result["status"] == "OK"
    assert result["cortex_id"] is None
    assert result["telegram_sent"] is enabled
    assert telegram.called is enabled
    meter = cost_meter.CostMeter("quick", task_id="unit", cap_override=1)
    meter.add_raw(cost_usd=2, step="test")
    with patch.object(cost_meter, "_send_telegram_alert") as alert:
        assert meter.check_cap()[0] is False
        assert alert.called is enabled


def test_html_deployment_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("COUNCIL_REPORTER_DEPLOY", raising=False)
    assert reporter._deploy_enabled() is False
    monkeypatch.setenv("COUNCIL_REPORTER_DEPLOY", "1")
    assert reporter._deploy_enabled() is True
