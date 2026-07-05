#!/bin/bash

# Audit Pro — Model Availability Pre-Flight Check
# Outputs one of: FULL_TRIANGLE | FULL_TRIANGLE_ASSUMED | CLAUDE_OPUS |
# GEMINI_OPUS | OPUS_SOLO | OPUS_SOLO_ASSUMED | SONNET_DOWNGRADE | ABORT
# Always exits 0 — output to stdout, errors to stderr.

set -euo pipefail
export PATH="${HOMEBREW_PREFIX:-/opt/homebrew}/bin:${PATH}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"

CLAUDE_BIN="${CLAUDE_BIN:-claude}"
USAGE_SCRIPT="${USAGE_SCRIPT:-}"

CLAUDE_CLI_OK=false
GEMINI_OK=false
OPUS_OK=false
OPUS_ASSUMED=false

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

# ─── Check Gemini ──────────────────────────────────────────────────────────
check_gemini() {
  if ! command -v gemini &>/dev/null; then
    echo "gemini binary not found in PATH" >&2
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
  if ! version_output=$($TIMEOUT_CMD 5 gemini --version 2>&1); then
    echo "gemini --version timed out or failed" >&2
    return 1
  fi

  if [[ -z "$version_output" ]]; then
    echo "gemini --version returned empty output" >&2
    return 1
  fi

  return 0
}

# ─── Check Opus usage headroom ─────────────────────────────────────────────
# Heuristic: if usage script exists and its output shows <85% Opus usage → OK
check_opus() {
  if [[ ! -f "$USAGE_SCRIPT" ]]; then
    echo "usage script unavailable — Opus headroom assumed, not verified" >&2
    OPUS_ASSUMED=true
    return 0
  fi

  local usage_output
  if ! usage_output=$(bash "$USAGE_SCRIPT" 2>/dev/null); then
    echo "usage script failed — Opus headroom assumed, not verified" >&2
    OPUS_ASSUMED=true
    return 0
  fi

  # Parse Opus usage percentage from output (pattern: "Opus: XX%" or "opus.*XX%")
  local opus_pct
  opus_pct=$(echo "$usage_output" | grep -iE 'opus[^0-9]*([0-9]+)%' | grep -oE '[0-9]+' | tail -1 || echo "0")

  if [[ -n "$opus_pct" ]] && [[ "$opus_pct" =~ ^[0-9]+$ ]]; then
    if [[ $opus_pct -ge 95 ]]; then
      echo "Opus usage at ${opus_pct}% — at hard cap" >&2
      return 1
    fi
    if [[ $opus_pct -ge 85 ]]; then
      echo "Opus usage at ${opus_pct}% — throttled (degraded mode)" >&2
      return 2  # special: degraded, not fully unavailable
    fi
  fi

  return 0
}

# ─── Run checks ────────────────────────────────────────────────────────────
check_claude_cli && CLAUDE_CLI_OK=true || true
check_gemini && GEMINI_OK=true || true

OPUS_DEGRADED=false
OPUS_CHECK_RESULT=0
check_opus || OPUS_CHECK_RESULT=$?

if [[ $OPUS_CHECK_RESULT -eq 0 ]]; then
  OPUS_OK=true
elif [[ $OPUS_CHECK_RESULT -eq 2 ]]; then
  OPUS_OK=true
  OPUS_DEGRADED=true
fi

# ─── Determine availability mode ───────────────────────────────────────────
# M9 FIX: Check external auditor options FIRST, then degrade only when no external auditor is available
if [[ "$OPUS_OK" == "false" ]]; then
  echo "SONNET_DOWNGRADE"
elif [[ "$CLAUDE_CLI_OK" == "true" ]] && [[ "$GEMINI_OK" == "true" ]]; then
  if [[ "$OPUS_ASSUMED" == "true" ]]; then
    echo "FULL_TRIANGLE_ASSUMED"
  else
    echo "FULL_TRIANGLE"
  fi
elif [[ "$CLAUDE_CLI_OK" == "true" ]] && [[ "$GEMINI_OK" == "false" ]]; then
  echo "CLAUDE_OPUS"
elif [[ "$CLAUDE_CLI_OK" == "false" ]] && [[ "$GEMINI_OK" == "true" ]]; then
  echo "GEMINI_OPUS"
elif [[ "$OPUS_DEGRADED" == "true" ]]; then
  # Opus is sole option AND degraded — data-collect only, defer verdict
  echo "SONNET_DOWNGRADE"
else
  if [[ "$OPUS_ASSUMED" == "true" ]]; then
    echo "OPUS_SOLO_ASSUMED"
  else
    echo "OPUS_SOLO"
  fi
fi

exit 0
