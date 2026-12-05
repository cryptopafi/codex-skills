"""Offline regressions for council model selection on the Codex CLI."""
import subprocess
from unittest.mock import patch

import pytest

from lib import _providers, advisor_gpt, codex_models, debate, runtime

read_catalog = codex_models.accessible_models


@pytest.fixture(autouse=True)
def catalog(monkeypatch):
    available = {"gpt-6.2-astra", "gpt-6.2-sol", "gpt-6-astra", "gpt-6.1-sol"}
    monkeypatch.setattr(codex_models, "accessible_models", lambda: frozenset(available))
    return available


@pytest.mark.parametrize("deliberation,model", [
    (False, "gpt-6.2-sol"),
    (True, "gpt-6.2-astra"),
])
def test_default_support_route(monkeypatch, deliberation, model):
    monkeypatch.delenv("COUNCIL_SUPPORT_PROVIDER", raising=False)
    monkeypatch.setenv("COUNCIL_RUNTIME", "codex")
    assert runtime.support_provider_key(deliberation=deliberation) == model


def test_explicit_support_provider_preserved(monkeypatch):
    monkeypatch.setenv("COUNCIL_SUPPORT_PROVIDER", "custom")
    assert runtime.support_provider_key(deliberation=True) == "custom"
    assert runtime.support_provider_key() == "custom"


def test_advisor_and_debate_share_model_and_effort():
    with patch.object(advisor_gpt._advisor_common, "run_advisor") as run:
        advisor_gpt.advise("<brief/>", task_id="unit")
    kwargs = run.call_args.kwargs
    assert kwargs["provider_key"] == "gpt-6.2-astra"
    assert kwargs["max_reasoning_kwargs"]["reasoning"] == {"effort": "high"}
    assert debate._get_max_reasoning_kwargs(kwargs["provider_key"])["reasoning"] == {"effort": "high"}


@pytest.mark.parametrize("provider,effort,expected", [
    ("gpt-6.2-astra", "high", "gpt-6.2-astra"),
    ("gpt-6.2-sol", "medium", "gpt-6.2-sol"),
    ("gpt-5.6-sol", "high", "gpt-6.2-astra"),
    ("sonnet-4-6", "medium", "gpt-6.2-sol"),
])
def test_codex_argv(provider, effort, expected):
    with patch.object(_providers, "codex_auth_present", return_value=True), \
         patch.object(_providers.shutil, "which", return_value="/fake/codex"), \
         patch.object(_providers.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "ok", "")) as run:
        _providers.call_provider(provider, "system", "task", reasoning={"effort": effort})
    argv = run.call_args.args[0]
    assert argv[argv.index("--model") + 1] == expected
    assert f"model_reasoning_effort={effort}" in argv


def test_triage_uses_medium_effort():
    from lib import triage

    with patch.object(_providers, "call_provider", return_value={"text": "OK"}) as call:
        triage._call_haiku("system", "task")
    assert call.call_args.args[0] == "gpt-6.2-sol"
    assert call.call_args.kwargs["reasoning"] == {"effort": "medium"}


def test_cli_fallback_roles_and_prices(catalog):
    catalog -= {"gpt-6.2-astra", "gpt-6.2-sol"}
    assert runtime.support_provider_label(deliberation=True) == "gpt-6-astra"
    assert runtime.support_provider_label() == "gpt-6.1-sol"
    with patch.object(advisor_gpt._advisor_common, "run_advisor") as run:
        advisor_gpt.advise("<brief/>", task_id="unit")
    key = run.call_args.kwargs["provider_key"]
    assert key == "gpt-6-astra"
    assert _providers.PROVIDER_REGISTRY[key]["price_in"] == 10 / 1e6
    assert debate._get_max_reasoning_kwargs(key)["reasoning"] == {"effort": "high"}
    with patch.object(_providers, "_call_codex_subprocess", return_value={"text": "ok"}) as call:
        response = _providers.call_provider("gpt-6.2-sol", "system", "task", reasoning={"effort": "medium"})
    assert call.call_args.kwargs["model"] == response["model"] == "gpt-6.1-sol"


def test_absent_model_family_is_an_error(catalog):
    catalog.clear()
    with pytest.raises(RuntimeError, match="offers none"):
        runtime.support_provider_label(deliberation=True)


@pytest.mark.parametrize("payload", ['{"models":[]}', '{"models":[{"slug":"old","visibility":"hide","supported_in_api":true}]}'])
def test_raw_catalog_hides_inaccessible_models(payload):
    read_catalog.cache_clear()
    completed = subprocess.CompletedProcess([], 0, payload, "")
    with patch.object(codex_models.subprocess, "run", return_value=completed) as run:
        assert read_catalog() == frozenset()
        assert run.call_args.args[0] == ["codex", "debug", "models"]
    read_catalog.cache_clear()


def test_catalog_failure_does_not_guess():
    read_catalog.cache_clear()
    with patch.object(codex_models.subprocess, "run", side_effect=subprocess.TimeoutExpired("codex", 15)):
        with pytest.raises(RuntimeError, match="Could not read"):
            read_catalog()


def test_provider_failure_does_not_retry_on_another_model():
    with patch.object(_providers, "_call_codex_subprocess", side_effect=_providers.PermanentProviderError("openai", "auth failed")) as call:
        with pytest.raises(_providers.PermanentProviderError, match="auth failed"):
            _providers.call_provider("gpt-6.2-astra", "system", "task")
    assert call.call_count == 1
