#!/bin/bash

# Audit Pro — Model Availability Pre-Flight Check
# Outputs one of: FULL_TRIANGLE | CLAUDE_CODEX | GLM_CODEX | CODEX_SOLO | ABORT
# Always exits 0 — output to stdout, errors to stderr.

set -euo pipefail
export PATH="${HOMEBREW_PREFIX:-/opt/homebrew}/bin:${PATH}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"

CLAUDE_BIN="${CLAUDE_BIN:-claude}"
CODEX_BIN="${CODEX_BIN:-codex}"

CLAUDE_CLI_OK=false
GLM_OK=false
CODEX_OK=false

# ─── Check Claude CLI Opus auditor ─────────────────────────────────────────
check_claude_cli() {
  if ! command -v "$CLAUDE_BIN" &>/dev/null; then
    echo "claude binary not found in PATH" >&2
    return 1
  fi

  local version_output
  if command -v gtimeout &>/dev/null; then
    TIMEOUT_CMD=gtimeout
  elif command -v timeout &>/dev/null; then
    TIMEOUT_CMD=timeout
  else
    echo "no timeout command available (install coreutils)" >&2
    return 1
  fi

  if ! version_output=$($TIMEOUT_CMD 5 "$CLAUDE_BIN" --version 2>&1); then
    echo "claude --version timed out or failed" >&2
    return 1
  fi

  if [[ -z "$version_output" ]]; then
    echo "claude --version returned empty output" >&2
    return 1
  fi

  return 0
}

# ─── Check Ollama Cloud GLM 5.2 ───────────────────────────────────────────
check_glm() {
  if [[ ! -x "$AUDIT_PRO_ROOT/scripts/glm-audit-dispatch.sh" ]]; then
    echo "GLM dispatch script unavailable" >&2
    return 1
  fi
  env AUDIT_PRO_ROOT="$AUDIT_PRO_ROOT" \
    bash "$AUDIT_PRO_ROOT/scripts/glm-audit-dispatch.sh" --preflight >/dev/null
}

# ─── Check Codex final authority ──────────────────────────────────────────
check_codex() {
  if ! command -v "$CODEX_BIN" >/dev/null 2>&1; then
    echo "codex binary not found in PATH" >&2
    return 1
  fi
  local version_output timeout_bin=""
  if command -v gtimeout >/dev/null 2>&1; then timeout_bin=gtimeout
  elif command -v timeout >/dev/null 2>&1; then timeout_bin=timeout
  fi
  if [[ -n "$timeout_bin" ]]; then
    version_output="$($timeout_bin 5 "$CODEX_BIN" --version 2>&1)" || return 1
  else
    version_output="$("$CODEX_BIN" --version 2>&1)" || return 1
  fi
  [[ -n "$version_output" ]]
}

# ─── Run checks ────────────────────────────────────────────────────────────
check_claude_cli && CLAUDE_CLI_OK=true || true
check_glm && GLM_OK=true || true
check_codex && CODEX_OK=true || true

# ─── Determine availability mode ───────────────────────────────────────────
# External lanes are discovery-only and cannot replace a missing Codex authority.
if [[ "$CODEX_OK" == "false" ]]; then
  echo "ABORT"
elif [[ "$CLAUDE_CLI_OK" == "true" ]] && [[ "$GLM_OK" == "true" ]]; then
  echo "FULL_TRIANGLE"
elif [[ "$CLAUDE_CLI_OK" == "true" ]] && [[ "$GLM_OK" == "false" ]]; then
  echo "CLAUDE_CODEX"
elif [[ "$CLAUDE_CLI_OK" == "false" ]] && [[ "$GLM_OK" == "true" ]]; then
  echo "GLM_CODEX"
else
  echo "CODEX_SOLO"
fi

exit 0
