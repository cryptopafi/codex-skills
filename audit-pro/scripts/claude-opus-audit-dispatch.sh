#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:${PATH}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"

# claude-opus-audit-dispatch.sh v1.0.0 — Direct Claude CLI Opus audit via claude -p
# Part of AUDIT-PRO plugin. External audit dispatch for Claude CLI Opus 4.8 leg.
# Usage: claude-opus-audit-dispatch.sh --preflight
#        claude-opus-audit-dispatch.sh --files "f1,f2" --tier STANDARD [--timeout 300]
# Deps: claude CLI (PATH), jq (>=1.6), perl (5.x), mktemp
# Optional: gtimeout (coreutils) or timeout — for dispatch timeout guard

# --- Constants ---
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
CLAUDE_AUDIT_MODEL="${CLAUDE_AUDIT_MODEL:-claude-opus-4-8}"
SANITIZE_SCRIPT="${SANITIZE_SCRIPT:-$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh}"
OUTPUT_DIR="${CLAUDE_AUDIT_OUTPUT:-$AUDIT_PRO_ROOT/output}"
MAX_RETRIES=4
INITIAL_BACKOFF=1
DEFAULT_TIMEOUT=600

# --- Argument Defaults ---
MODE=""
FILES=""
TIER="STANDARD"
TIMEOUT="$DEFAULT_TIMEOUT"
PAYLOAD_FILE=""
RUBRIC_FILE=""

# --- Parse Arguments ---
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) echo "claude-opus-audit-dispatch.sh v1.0.0 — Direct Claude CLI Opus audit"
               echo "Usage: $0 --preflight"
               echo "       $0 --files 'f1,f2' --tier STANDARD [--timeout 300]"
               echo "Deps: claude CLI, jq, perl, mktemp, gtimeout|timeout (optional)"
               exit 0 ;;
    --preflight) MODE="preflight"; shift ;;
    --files) FILES="$2"; shift 2 ;;
    --tier) TIER="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --payload-file) PAYLOAD_FILE="$2"; shift 2 ;;
    --rubric-file) RUBRIC_FILE="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

# --- Utility ---
log() { echo "[claude-opus-audit] $(date +%H:%M:%S) $*" >&2; }

# --- Function: preflight ---
preflight() {
  local errors=0

  if ! command -v "$CLAUDE_BIN" &>/dev/null; then
    log "FAIL: claude CLI not found in PATH"
    errors=$((errors + 1))
  else
    log "OK: claude CLI found"
  fi

  mkdir -p "$OUTPUT_DIR"

  if [[ $errors -gt 0 ]]; then
    log "PREFLIGHT FAILED: $errors error(s)"
    return 1
  fi

  log "PREFLIGHT PASSED"
  return 0
}

# --- Function: build_prompt ---
build_prompt() {
  local prompt_file="$1"
  local sanitized_payload="$2"

  cat > "$prompt_file" <<'PROMPT_HEADER'
You are a senior code auditor performing an AUDIT-PRO audit. Score each dimension D1-D8 using the NPLF scale (N=1, P=2, L=3, F=4). Return ONLY valid JSON — no markdown, no explanation, no code fences.

IMPORTANT: Audit ALL files in the payload below, not just the first one. Produce findings from EVERY file that has issues. The target field should describe the overall system being audited, not a single file.

## NPLF Calibration
- F (4, Fully defined): 86-100% complete, zero ambiguity, all paths covered
- L (3, Largely defined): 51-85% complete, minor gaps, main paths covered
- P (2, Partially defined): 16-50% complete, significant gaps, some paths missing
- N (1, Not defined): 0-15%, absent or placeholder only

## Dimensions (AUDIT-PRO S9 canonical — use these exact names)
- D1: Completeness (all FORGE sections §1-§7 present? All components declared?)
- D2: Accuracy (claims verified? cross-references consistent? no contradictions?)
- D3: Verifiability (VK emissions defined? VERIFY checklist? measurable criteria?)
- D4: Clarity (unambiguous? first-read understandable? glossary for jargon?)
- D5: Consistency (naming, paths, formats uniform across all files?)
- D6: Safety (anti-patterns documented? secrets protected? failure modes handled?)
- D7: Adequacy (solves stated problem? covers all use cases? appropriate scope?)
- D8: Maintainability (versioned? changelog? modular? update protocol?)

## Verdict Rules
- External model verdicts are discovery-only; the in-session reconciler owns the final authoritative verdict.
- PASS: total >= 3.5 AND 0 CRITICAL findings AND 0 HIGH findings
- CONDITIONAL: total 2.5-3.49 OR any CRITICAL/HIGH finding
- FAIL: total < 2.5
- FAIL override: 2+ CRITICAL findings

## Self-Challenge (before finalizing)
Before emitting your JSON, re-read each CRITICAL/HIGH finding and ask:
1. Could this be intentional? (Look for INTENTIONAL comments or documented rationale)
2. Is there a code path I missed that handles this?
3. Am I giving credit for context not explicitly written in the file?
Downgrade or remove findings that fail this check.

## Anti-Patterns (do NOT do these)
- Do NOT inflate scores — a score of 2.0 is acceptable if the file has real gaps
- Do NOT invent findings that are not evidenced by specific lines in the file
- Do NOT flag style/formatting issues — only logic, security, structure, and compliance
- Do NOT produce findings with confidence below 50

## Glossary (standardized terms used in dimensions)
- optional knowledge-store: Internal knowledge base API. D5 checks if the file logs results to optional knowledge-store.
- VK (Verification Key): A structured log emission confirming a step completed.
- Enforcement Loop: WHERE / WHEN / HOW / CONNECT / VERIFY anchors.
- NPLF: Scoring scale — N(1)=Not defined, P(2)=Partially, L(3)=Largely, F(4)=Fully defined.
- Procedure: A markdown SOP with §1-§7 sections.
- Skill: A SKILL.md file with YAML frontmatter + execution steps.

## Required Output JSON Format
```json
{
  "model": "claude-opus-4.8",
  "target": "<filename>",
  "verdict": "PASS|CONDITIONAL|FAIL",
  "nplf": {"d1": N, "d2": N, "d3": N, "d4": N, "d5": N, "d6": N, "d7": N, "d8": N, "total": N.NN},
  "findings": [
    {"id": "F1", "severity": "CRITICAL|HIGH|MEDIUM|LOW", "file": "<path>", "line": 0, "category": "logic|security|naming|protocol|fitness|compat", "summary": "...", "fix": "...", "confidence": 85, "source": "claude-opus-4.8"}
  ]
}
```

## Example Output (calibration)
```json
{
  "model": "claude-opus-4.8",
  "target": "example-procedure.md",
  "verdict": "CONDITIONAL",
  "nplf": {"d1": 3, "d2": 4, "d3": 2, "d4": 3, "d5": 1, "d6": 3, "d7": 2, "d8": 3, "total": 2.63},
  "findings": [
    {"id": "F1", "severity": "HIGH", "file": "example.md", "line": 42, "category": "logic", "summary": "Enforcement loop missing VERIFY anchor", "fix": "Add VERIFY section with concrete checklist", "confidence": 85, "source": "claude-opus-4.8"}
  ]
}
```
PROMPT_HEADER

  # Append rubric if provided
  if [[ -n "$RUBRIC_FILE" && -f "$RUBRIC_FILE" ]]; then
    echo "" >> "$prompt_file"
    echo "## Additional Rubric" >> "$prompt_file"
    cat "$RUBRIC_FILE" >> "$prompt_file"
  fi

  # Append sanitized payload
  echo "" >> "$prompt_file"
  echo "## Files to Audit" >> "$prompt_file"
  echo "" >> "$prompt_file"
  cat "$sanitized_payload" >> "$prompt_file"

  log "Prompt built: $(wc -l < "$prompt_file") lines"
}

# --- Function: validate_output ---
validate_output() {
  local output_file="$1"

  if [[ ! -f "$output_file" || ! -s "$output_file" ]]; then
    log "WARN: output file empty or missing"
    return 1
  fi

  # Try direct jq parse
  if jq -e '.findings' "$output_file" &>/dev/null; then
    log "OK: output is valid JSON with findings"
    return 0
  fi

  # Fallback: extract JSON from markdown code fence
  log "WARN: trying markdown fence extraction"
  local extracted
  extracted=$(sed -n '/^```json/,/^```$/p' "$output_file" | sed '1d;$d')
  if [[ -n "$extracted" ]] && echo "$extracted" | jq -e '.findings' &>/dev/null; then
    echo "$extracted" > "$output_file"
    log "OK: extracted JSON from markdown fence"
    return 0
  fi

  # Fallback: extract first { ... } block via perl (cross-platform PCRE)
  log "WARN: trying raw JSON extraction"
  extracted=$(perl -0777 -ne 'print $1 if /(\{[\s\S]*\})/m' "$output_file" 2>/dev/null | head -c 100000 || true)
  if [[ -n "$extracted" ]] && echo "$extracted" | jq -e '.findings' &>/dev/null; then
    echo "$extracted" > "$output_file"
    log "OK: extracted raw JSON block"
    return 0
  fi

  log "ERROR: could not extract valid JSON from output"
  return 1
}

# --- Function: dispatch_with_retry ---
dispatch_with_retry() {
  local prompt_file="$1"
  local backoff="$INITIAL_BACKOFF"
  local attempt=0
  local timestamp
  timestamp=$(date +%s)
  local output_file="${OUTPUT_DIR}/claude-opus-audit-${timestamp}.json"

  # Determine timeout command
  local timeout_cmd="gtimeout"
  if ! command -v gtimeout &>/dev/null; then
    timeout_cmd="timeout"
    if ! command -v timeout &>/dev/null; then
      log "WARN: no timeout command available, running without timeout"
      timeout_cmd=""
    fi
  fi

  while [[ $attempt -lt $MAX_RETRIES ]]; do
    attempt=$((attempt + 1))
    log "Attempt $attempt/$MAX_RETRIES (timeout=${TIMEOUT}s)"

    local exit_code=0
    local stderr_file
    stderr_file=$(mktemp /tmp/claude-opus-stderr-XXXXXXXXXXXX)
    if [[ -n "$timeout_cmd" ]]; then
      $timeout_cmd --signal=KILL "${TIMEOUT}s" "$CLAUDE_BIN" -p --model "$CLAUDE_AUDIT_MODEL" --permission-mode dontAsk --tools "" --output-format text --input-format text < "$prompt_file" > "$output_file" 2>"$stderr_file" || exit_code=$?
    else
      "$CLAUDE_BIN" -p --model "$CLAUDE_AUDIT_MODEL" --permission-mode dontAsk --tools "" --output-format text --input-format text < "$prompt_file" > "$output_file" 2>"$stderr_file" || exit_code=$?
    fi
    # Log stderr for diagnostics (mirrors codex dispatch pattern)
    if [[ -s "$stderr_file" ]]; then
      log "stderr: $(head -5 "$stderr_file")"
    fi
    rm -f "$stderr_file"

    case $exit_code in
      0)
        if validate_output "$output_file"; then
          log "SUCCESS: audit output at $output_file"
          echo "$output_file"
          return 0
        fi
        log "WARN: claude returned 0 but output invalid"
        ;;
      124|137)
        if validate_output "$output_file"; then
          log "SUCCESS: audit output at $output_file (process timed out after output, likely SessionEnd hook)"
          echo "$output_file"
          return 0
        fi
        log "WARN: timeout after ${TIMEOUT}s"
        ;;
      *)
        if validate_output "$output_file"; then
          log "SUCCESS: audit output at $output_file (non-zero exit after valid output)"
          echo "$output_file"
          return 0
        fi
        log "WARN: claude exec failed with exit code $exit_code"
        ;;
    esac

    if [[ $attempt -lt $MAX_RETRIES ]]; then
      log "Retrying in ${backoff}s..."
      sleep "$backoff"
      backoff=$((backoff * 2))
    fi
  done

  log "ERROR: all $MAX_RETRIES attempts failed"
  return 1
}

# --- Main ---
main() {
  case "$MODE" in
    preflight)
      preflight
      exit $?
      ;;
  esac

  if [[ -z "$FILES" && -z "$PAYLOAD_FILE" ]]; then
    echo "Usage: $0 --files 'file1,file2' --tier STANDARD [--timeout 300]" >&2
    echo "       $0 --payload-file /path/to/sanitized.txt --tier STANDARD" >&2
    echo "       $0 --preflight" >&2
    exit 1
  fi

  mkdir -p "$OUTPUT_DIR"

  if ! preflight; then
    log "ABORT: preflight failed"
    exit 1
  fi

  # Create temp directory
  local tmpdir
  tmpdir=$(mktemp -d /tmp/claude-opus-audit-XXXXXXXXXXXX)
  trap "rm -rf '$tmpdir'" EXIT

  # Sanitize payload
  local sanitized_file
  if [[ -n "$PAYLOAD_FILE" ]]; then
    sanitized_file="$PAYLOAD_FILE"
  else
    sanitized_file="${tmpdir}/sanitized.txt"
    local file_array=()
    local source_files_value=""
    IFS=',' read -r -a file_array <<< "$FILES"
    for f in "${file_array[@]}"; do
      [[ -z "$f" ]] && continue
      if [[ -n "$source_files_value" ]]; then
        source_files_value+=$'
'
      fi
      source_files_value+="$f"
    done
    export SOURCE_FILES="$source_files_value"
    export SOURCE_FILES_FORMAT="newline"

    local raw_file="${tmpdir}/raw.txt"
    for f in "${file_array[@]}"; do
      [[ -z "$f" ]] && continue
      if [[ -f "$f" ]]; then
        echo "=== FILE: $f ===" >> "$raw_file"
        cat "$f" >> "$raw_file"
        echo "" >> "$raw_file"
      else
        log "WARN: file not found: $f"
      fi
    done

    if [[ -x "$SANITIZE_SCRIPT" ]]; then
      if ! bash "$SANITIZE_SCRIPT" "$raw_file" > "$sanitized_file"; then
        log "ERROR: sanitize failed — ABORTING external dispatch (secret exfiltration prevention)"
        exit 1
      fi
    else
      log "ERROR: sanitize script not found or not executable at $SANITIZE_SCRIPT — ABORTING external dispatch"
      exit 1
    fi
  fi

  # Build prompt
  local prompt_file="${tmpdir}/prompt.txt"
  build_prompt "$prompt_file" "$sanitized_file"

  # Dispatch
  local result_file
  if ! result_file=$(dispatch_with_retry "$prompt_file"); then
    log "DISPATCH FAILED"
    exit 1
  fi

  echo "$result_file"
  log "DONE: findings at $result_file"
}

main
