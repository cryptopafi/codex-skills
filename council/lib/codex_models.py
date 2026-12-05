"""Resolve council model preferences against the current Codex CLI catalog."""
from functools import lru_cache
import json
import subprocess


CODEX_MODEL_CANDIDATES = {
    "gpt-6.2-astra": ("gpt-6.2-astra", "gpt-6-astra"),
    "gpt-6.2-sol": ("gpt-6.2-sol", "gpt-6.1-sol"),
    "gpt-6-astra": ("gpt-6-astra",),
    "gpt-6.1-sol": ("gpt-6.1-sol",),
}


@lru_cache(maxsize=1)
def accessible_models() -> frozenset[str]:
    try:
        process = subprocess.run(
            ["codex", "debug", "models"], capture_output=True, text=True,
            timeout=15, check=True,
        )
        records = json.loads(process.stdout)["models"]
        if not isinstance(records, list):
            raise ValueError("expected a models array")
        return frozenset(
            item["slug"] for item in records
            if item.get("visibility") == "list" and item.get("supported_in_api") is True
            and isinstance(item.get("slug"), str)
        )
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError, AttributeError) as exc:
        raise RuntimeError("Could not read the accessible model catalog from codex debug models") from exc


def effective_model(preferred: str) -> str:
    candidates = CODEX_MODEL_CANDIDATES.get(preferred)
    if candidates is None:
        return preferred  # Non-OpenAI providers are resolved by the council registry.
    catalog = accessible_models()
    for model in candidates:
        if model in catalog:
            return model
    raise RuntimeError("Codex CLI catalog offers none of the council routes: " + ", ".join(candidates))
