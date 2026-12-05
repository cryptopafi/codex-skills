"""
runtime.py -- Runtime-aware support-model routing for /council.

Advisor lanes stay fixed:
  - Ollama Cloud GLM 5.2
  - Claude Opus 4.8
  - GPT-6.2 Astra

Non-advisor support steps use the host runtime's native model:
  - Codex/.agents -> GPT-6.2 Sol for preparation and GPT-6.2 Astra for synthesis via Codex OAuth
  - Claude Code   -> Claude Opus 4.8 via Claude CLI/OAuth

Override with COUNCIL_SUPPORT_PROVIDER when an operator needs an explicit
provider key.
"""

from __future__ import annotations

import os
from pathlib import Path

from .codex_models import effective_model


def runtime_name() -> str:
    """Infer the active runtime from the installed skill path."""
    override = os.environ.get("COUNCIL_RUNTIME")
    if override:
        return override

    parts = set(Path(__file__).resolve().parts)
    if ".claude" in parts:
        return "claude-code"
    if ".codex" in parts:
        return "codex"
    if ".agents" in parts:
        return "codex"
    return "codex"


def support_provider_key(*, deliberation: bool = False) -> str:
    """Return the provider key for non-advisor support calls."""
    override = os.environ.get("COUNCIL_SUPPORT_PROVIDER")
    if override:
        return override
    if runtime_name() == "claude-code":
        return "opus-4-8"
    return "gpt-6.2-astra" if deliberation else "gpt-6.2-sol"


def support_provider_label(*, deliberation: bool = False) -> str:
    """Human-readable label for ledgers and reports."""
    return effective_model(support_provider_key(deliberation=deliberation))


def telegram_delivery_enabled() -> bool:
    """A caller may opt in to Telegram for an explicitly requested delivery."""
    return os.environ.get("COUNCIL_TELEGRAM_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}
