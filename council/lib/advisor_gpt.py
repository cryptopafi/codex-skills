"""OpenAI advisor lane (Advisor C) using the Codex CLI at high reasoning effort."""

from __future__ import annotations

from . import _advisor_common
from .codex_models import effective_model

# FIX-H2: expose PROVIDER_KEY for vendor-diversity startup check
PROVIDER_KEY = "gpt-6.2-astra"


def advise(brief_xml: str, *, task_id: str, depth: str = "standard") -> dict:
    """
    GPT-6.2 Astra advisor lane (Advisor C).

    Args:
        brief_xml: Canonical <council_brief> XML from normalize.py.
        task_id:   Council task identifier for VK markers.
        depth:     "quick" | "standard" | "deep". Drives request timeout.

    Returns:
        Structured advisor dict. See _advisor_common.run_advisor() for full schema.
    """
    return _advisor_common.run_advisor(
        provider_key=effective_model(PROVIDER_KEY),
        advisor_label="C",
        brief_xml=brief_xml,
        task_id=task_id,
        depth=depth,
        max_reasoning_kwargs={
            "reasoning": {"effort": "high"},
            "text": {"verbosity": "high"},
            "_use_responses_api": True,
        },
    )
