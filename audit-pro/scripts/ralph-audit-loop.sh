#!/bin/bash

# Audit Pro — Ralph Loop Stop Hook
# Convergence control for Opus audit → Sonnet fix → re-audit cycle
# Based on Ralph Loop stop-hook.sh pattern (claude-plugins-official)

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"

# ─── State file location ───────────────────────────────────────────────────
STATE_FILE="${AUDIT_PRO_STATE:-$AUDIT_PRO_ROOT/state/audit-pro-loop.local.md}"
LOCK_DIR="${AUDIT_PRO_LOCK_DIR:-$AUDIT_PRO_ROOT/state/locks}"

# ─── FM-5: PID lock — prevent concurrent audits on same target ────────────
acquire_lock() {
  local target_hash="$1"
  mkdir -p "$LOCK_DIR"
  local lock_file="${LOCK_DIR}/${target_hash}.lock"

  if [[ -f "$lock_file" ]]; then
    local lock_pid
    lock_pid=$(cat "$lock_file" 2>/dev/null || echo "0")
    # Check if the PID is still running
    if kill -0 "$lock_pid" 2>/dev/null; then
      echo "⚠️  Another audit is running on this target (PID $lock_pid). Skipping." >&2
      exit 0
    else
      # Stale lock — previous process died
      echo "⚠️  Stale lock found (PID $lock_pid dead). Cleaning up." >&2
      rm -f "$lock_file"
    fi
  fi

  # Write our PID
  echo $$ > "$lock_file"
  # Trap to release lock on exit
  trap "rm -f '$lock_file'" EXIT
}

release_lock() {
  local target_hash="$1"
  rm -f "${LOCK_DIR}/${target_hash}.lock"
}

# ─── Read hook input from stdin ────────────────────────────────────────────
HOOK_INPUT=$(cat)

# ─── Guard: no state file → allow exit ─────────────────────────────────────
if [[ ! -f "$STATE_FILE" ]]; then
  exit 0
fi

# ─── Parse YAML frontmatter ────────────────────────────────────────────────
FRONTMATTER=$(sed -n '/^---$/,/^---$/{ /^---$/d; p; }' "$STATE_FILE")

parse_field() {
  local field="$1"
  echo "$FRONTMATTER" | grep "^${field}:" | sed "s/${field}: *//" | sed "s/^['\"]//;s/['\"]$//" | head -1
}

SESSION_ID=$(parse_field "session_id")
ITERATION=$(parse_field "iteration")
MAX_ITERATIONS=$(parse_field "max_iterations")
MAX_AGE_MINUTES=$(parse_field "max_age_minutes")
PREVIOUS_SCORE=$(parse_field "previous_score")
TARGET_TYPE=$(parse_field "target_type")
TARGET_PATH=$(parse_field "target_path")
MODE=$(parse_field "mode")
STARTED_AT=$(parse_field "started_at")
CONFIRMED=$(parse_field "pafi_confirmed")

# ─── Session isolation ─────────────────────────────────────────────────────
HOOK_SESSION=$(echo "$HOOK_INPUT" | jq -r '.session_id // ""' 2>/dev/null || true)
if [[ -n "$SESSION_ID" ]] && [[ -n "$HOOK_SESSION" ]] && [[ "$SESSION_ID" != "$HOOK_SESSION" ]]; then
  # Different session started this loop — do not interfere
  exit 0
fi

# ─── FM-5: Acquire PID lock if target_path available ─────────────────────
if [[ -n "$TARGET_PATH" ]]; then
  TARGET_HASH=$(echo -n "$TARGET_PATH" | shasum -a 256 | cut -d' ' -f1 | head -c 16)
  acquire_lock "$TARGET_HASH"
fi

# ─── Staleness check ───────────────────────────────────────────────────────
if [[ -n "$STARTED_AT" ]] && [[ -n "$MAX_AGE_MINUTES" ]] && [[ "$MAX_AGE_MINUTES" =~ ^[0-9]+$ ]]; then
  # M6 FIX: Validate timestamp format before parsing (reject offset/fractional seconds)
  if [[ ! "$STARTED_AT" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]; then
    echo "⚠️  STARTED_AT format invalid ('$STARTED_AT'). Expected: YYYY-MM-DDTHH:MM:SSZ. Skipping staleness check." >&2
    STARTED_EPOCH=0
  elif [[ "$(uname -s)" == "Darwin" ]]; then
    STARTED_EPOCH=$(date -j -f "%Y-%m-%dT%H:%M:%SZ" "$STARTED_AT" "+%s" 2>/dev/null || echo "0")
  else
    STARTED_EPOCH=$(date -d "$STARTED_AT" "+%s" 2>/dev/null || echo "0")
  fi
  NOW_EPOCH=$(date "+%s")
  AGE_MINUTES=$(( (NOW_EPOCH - STARTED_EPOCH) / 60 ))

  if [[ $STARTED_EPOCH -gt 0 ]] && [[ $AGE_MINUTES -gt $MAX_AGE_MINUTES ]]; then
    echo "⚠️  Audit Pro loop stale (age: ${AGE_MINUTES}min > max: ${MAX_AGE_MINUTES}min) — resetting." >&2
    rm -f "$STATE_FILE"
    exit 0
  fi
fi

# ─── Validate numeric fields ───────────────────────────────────────────────
validate_numeric() {
  local val="$1"
  local name="$2"
  if [[ ! "$val" =~ ^[0-9]+$ ]]; then
    echo "⚠️  Audit Pro loop: state file corrupted (field '$name' = '$val') — deleting." >&2
    rm -f "$STATE_FILE"
    exit 0
  fi
}

validate_numeric "$ITERATION" "iteration"
validate_numeric "$MAX_ITERATIONS" "max_iterations"

# Validate previous_score is a number (may have decimal)
if [[ -n "$PREVIOUS_SCORE" ]] && ! [[ "$PREVIOUS_SCORE" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
  echo "⚠️  Audit Pro loop: state file corrupted (field 'previous_score' = '$PREVIOUS_SCORE') — deleting." >&2
  rm -f "$STATE_FILE"
  exit 0
fi

# ─── Max iterations check ──────────────────────────────────────────────────
if [[ $MAX_ITERATIONS -gt 0 ]] && [[ $ITERATION -ge $MAX_ITERATIONS ]]; then
  echo "🛑 Audit Pro loop: max iterations ($MAX_ITERATIONS) reached." >&2
  rm -f "$STATE_FILE"
  exit 0
fi

# ─── CODE targets: require Pafi confirmation ───────────────────────────────
if [[ "$TARGET_TYPE" == "code" ]]; then
  if [[ "$CONFIRMED" != "true" ]]; then
    # Code targets require explicit confirmation — allow exit so Pafi can review
    exit 0
  fi
fi

# ─── Read current audit score from transcript ──────────────────────────────
TRANSCRIPT_PATH=$(echo "$HOOK_INPUT" | jq -r '.transcript_path // ""' 2>/dev/null || true)

CURRENT_SCORE="0.0"
if [[ -n "$TRANSCRIPT_PATH" ]] && [[ -f "$TRANSCRIPT_PATH" ]]; then
  # Extract most recent NPLF score from transcript (pattern: "score: 3.X" or "Score: 3.X/4")
  set +e
  TRANSCRIPT_MATCHES=$(grep '"role":"assistant"' "$TRANSCRIPT_PATH" | tail -n 100)
  if [[ -z "$TRANSCRIPT_MATCHES" ]]; then echo "⚠️ No assistant messages found in transcript" >&2; fi
  LAST_LINES="$TRANSCRIPT_MATCHES"
  if [[ -n "$LAST_LINES" ]]; then
    LAST_OUTPUT=$(echo "$LAST_LINES" | jq -rs '
      map(.message.content[]? | select(.type == "text") | .text) | last // ""
    ' 2>/dev/null || echo "")

    # Extract score — look for patterns like "3.5/4" or "Score: 3.5" or "combined: 3.5"
    EXTRACTED=$(echo "$LAST_OUTPUT" | grep -oE '([Ss]core|combined|NPLF)[^0-9]*([0-9]+\.[0-9]+)' | grep -oE '[0-9]+\.[0-9]+' | tail -1 || true)
    if [[ -n "$EXTRACTED" ]]; then
      CURRENT_SCORE="$EXTRACTED"
    fi

    # M7 FIX: Match severity from JSON fields OR markdown finding headers
    # JSON format: "severity": "CRITICAL"
    # Markdown format: | CRITICAL | or **CRITICAL** or [F1] CRITICAL or ## CRITICAL
    HAS_CRITICAL=$(echo "$LAST_OUTPUT" | grep -cE '"severity":\s*"CRITICAL"|^\|\s*CRITICAL\s*\||^\*\*CRITICAL\*\*|\[F[0-9]+\]\s*CRITICAL|^##.*CRITICAL' || true)
    HAS_HIGH=$(echo "$LAST_OUTPUT" | grep -cE '"severity":\s*"HIGH"|^\|\s*HIGH\s*\||^\*\*HIGH\*\*|\[F[0-9]+\]\s*HIGH|^##.*HIGH' || true)
  fi
  set -e
fi

# ─── Non-code: convergence check ───────────────────────────────────────────
# PASS: score ≥ 3.5 AND 0 critical AND 0 high
SCORE_PASS=false
SCORE_FLOAT_GTE_35=false

# Compare floats using awk
if awk "BEGIN { exit !($CURRENT_SCORE >= 3.5) }" 2>/dev/null; then
  SCORE_FLOAT_GTE_35=true
fi

if [[ "$SCORE_FLOAT_GTE_35" == "true" ]] && [[ "${HAS_CRITICAL:-0}" -eq 0 ]] && [[ "${HAS_HIGH:-0}" -eq 0 ]]; then
  SCORE_PASS=true
fi

if [[ "$SCORE_PASS" == "true" ]]; then
  echo "✅ Audit Pro loop: PASS (score=${CURRENT_SCORE}, 0 critical, 0 high)" >&2
  rm -f "$STATE_FILE"
  exit 0
fi

# Plateau check: |current - previous| < 0.1
if [[ -n "$PREVIOUS_SCORE" ]] && [[ "$PREVIOUS_SCORE" != "0.0" ]] && [[ "$PREVIOUS_SCORE" != "0" ]]; then
  DELTA=$(awk "BEGIN { d = $CURRENT_SCORE - $PREVIOUS_SCORE; if (d < 0) d = -d; print d }")
  if awk "BEGIN { exit !($DELTA < 0.1) }" 2>/dev/null; then
    echo "📊 Audit Pro loop: plateau detected (delta=${DELTA} < 0.1) — stopping." >&2
    rm -f "$STATE_FILE"
    exit 0
  fi
fi

# ─── Not converged — continue loop ─────────────────────────────────────────
NEXT_ITERATION=$((ITERATION + 1))

# Extract prompt body (everything after closing ---)
PROMPT_TEXT=$(awk '/^---$/{i++; next} i>=2' "$STATE_FILE")

if [[ -z "$PROMPT_TEXT" ]]; then
  echo "⚠️  Audit Pro loop: no prompt body found in state file — stopping." >&2
  rm -f "$STATE_FILE"
  exit 0
fi

# ─── Atomic state update ───────────────────────────────────────────────────
TEMP_FILE="${STATE_FILE}.tmp.$$"
# Preserve lock file cleanup — combine with temp file cleanup
if [[ -n "${TARGET_HASH:-}" ]]; then
  trap "rm -f '$TEMP_FILE' '${LOCK_DIR}/${TARGET_HASH}.lock'" EXIT
else
  trap "rm -f '$TEMP_FILE'" EXIT
fi

sed \
  -e "s/^iteration: .*/iteration: $NEXT_ITERATION/" \
  -e "s/^previous_score: .*/previous_score: $CURRENT_SCORE/" \
  "$STATE_FILE" > "$TEMP_FILE"
mv "$TEMP_FILE" "$STATE_FILE"
# Restore lock-only cleanup (temp file already moved)
if [[ -n "${TARGET_HASH:-}" ]]; then
  trap "rm -f '${LOCK_DIR}/${TARGET_HASH}.lock'" EXIT
else
  trap - EXIT
fi

# ─── Output block decision ─────────────────────────────────────────────────
SYSTEM_MSG="🔄 Audit loop iteration ${NEXT_ITERATION}/${MAX_ITERATIONS} | score=${CURRENT_SCORE} | Sonnet fix → Opus re-audit"

jq -n \
  --arg prompt "$PROMPT_TEXT" \
  --arg reason "Sonnet fix findings → Opus re-audit (iteration ${NEXT_ITERATION}/${MAX_ITERATIONS}, prev_score=${CURRENT_SCORE})" \
  --arg msg "$SYSTEM_MSG" \
  '{
    "decision": "block",
    "reason": $reason,
    "systemMessage": $msg
  }'

exit 0
