#!/usr/bin/env bash
set -euo pipefail
export PATH="${HOMEBREW_PREFIX:-/opt/homebrew}/bin:${PATH}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"

# codex-audit-dispatch.sh v1.1.0 — Direct GPT-5.4 audit via codex exec
# Part of AUDIT-PRO plugin. Resolves E4 in operational-errata.md.
# Usage: codex-audit-dispatch.sh --preflight
#        codex-audit-dispatch.sh --files "f1,f2" --tier STANDARD [--timeout 300]
# Deps: codex (>=0.115), jq (>=1.6), perl (>=5.10), base64, sed, mktemp
# Optional: gtimeout (coreutils) or timeout — for dispatch timeout guard

# --- Constants ---
CODEX_BIN="${CODEX_BIN:-codex}"
AUTH_FILE="${CODEX_AUTH_FILE:-$AUDIT_PRO_ROOT/state/codex-auth.json}"
STATUS_FILE="${CODEX_STATUS_FILE:-$AUDIT_PRO_ROOT/state/codex-status.json}"
SANITIZE_SCRIPT="${SANITIZE_SCRIPT:-$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh}"
SCHEMA_FILE="${CODEX_AUDIT_SCHEMA:-$AUDIT_PRO_ROOT/scripts/legacy/codex-audit-schema.json}"
OUTPUT_DIR="${CODEX_AUDIT_OUTPUT:-$AUDIT_PRO_ROOT/output}"
MAX_RETRIES=4
INITIAL_BACKOFF=1
DEFAULT_TIMEOUT=300

# --- Argument Defaults ---
MODE=""
FILES=""
TIER="STANDARD"
TIMEOUT="$DEFAULT_TIMEOUT"
PAYLOAD_FILE=""
RUBRIC_FILE=""
TARGET_DESC=""

# --- Parse Arguments ---
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) echo "codex-audit-dispatch.sh v1.1.0 — Direct GPT-5.4 audit via codex exec"
               echo "Usage: $0 --preflight"
               echo "       $0 --files 'f1,f2' --tier STANDARD [--timeout 300]"
               echo "       $0 --payload-file /path/to/sanitized.txt --tier STANDARD"
               echo "Deps: codex, jq, perl, base64, sed, mktemp, gtimeout|timeout (optional)"
               exit 0 ;;
    --preflight) MODE="preflight"; shift ;;
    --files) FILES="$2"; shift 2 ;;
    --tier) TIER="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --payload-file) PAYLOAD_FILE="$2"; shift 2 ;;
    --rubric-file) RUBRIC_FILE="$2"; shift 2 ;;
    --target) TARGET_DESC="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

# --- Utility: stderr logging ---
log() { echo "[codex-audit] $(date +%H:%M:%S) $*" >&2; }

# --- Function: check_auth_freshness ---
check_auth_freshness() {
  if [[ ! -f "$AUTH_FILE" ]]; then
    log "ERROR: auth.json not found at $AUTH_FILE"
    return 1
  fi

  local access_token
  # Try .tokens.access_token first (agent CLI format), then .access_token (fallback)
  access_token=$(jq -r '.tokens.access_token // .access_token // empty' "$AUTH_FILE" 2>/dev/null || true)
  if [[ -z "$access_token" ]]; then
    log "ERROR: no access_token in auth.json"
    return 1
  fi

  # Decode JWT middle segment to extract exp claim
  local payload_b64
  payload_b64=$(echo "$access_token" | cut -d'.' -f2)
  # Add padding if needed
  local padded="$payload_b64"
  case $(( ${#padded} % 4 )) in
    2) padded="${padded}==" ;;
    3) padded="${padded}=" ;;
  esac

  local exp_epoch
  exp_epoch=$(echo "$padded" | base64 -d 2>/dev/null | jq -r '.exp // 0' 2>/dev/null || echo "0")
  local now_epoch
  now_epoch=$(date +%s)

  if [[ "$exp_epoch" -le "$now_epoch" ]]; then
    log "WARN: access_token expired (exp=$exp_epoch, now=$now_epoch). Attempting refresh..."
    if "$CODEX_BIN" auth refresh 2>/dev/null; then
      log "OK: token refreshed"
      return 0
    else
      log "ERROR: token refresh failed. Run 'codex login' manually."
      return 1
    fi
  fi

  local remaining=$(( exp_epoch - now_epoch ))
  log "OK: token valid for ${remaining}s"
  return 0
}

# --- Function: preflight ---
preflight() {
  local errors=0

  # 1. Check codex binary
  if ! command -v "$CODEX_BIN" &>/dev/null; then
    log "FAIL: codex binary not found at $CODEX_BIN"
    errors=$((errors + 1))
  else
    log "OK: codex binary found"
  fi

  # 2. Check codex-status.json
  if [[ -f "$STATUS_FILE" ]]; then
    local healthy
    healthy=$(jq -r '.healthy // false' "$STATUS_FILE" 2>/dev/null || echo "false")
    if [[ "$healthy" != "true" ]]; then
      log "FAIL: codex-status.json healthy=$healthy"
      errors=$((errors + 1))
    else
      log "OK: codex-status.json healthy=true"
    fi
  else
    log "WARN: codex-status.json not found, proceeding anyway"
  fi

  # 3. Check auth freshness
  if ! check_auth_freshness; then
    errors=$((errors + 1))
  fi

  # 4. Check sanitize script
  if [[ ! -x "$SANITIZE_SCRIPT" ]]; then
    log "WARN: sanitize-payload.sh not executable at $SANITIZE_SCRIPT"
  fi

  # 5. Ensure output dir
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
You are a senior code auditor performing an AUDIT-PRO audit. Score each dimension D1-D8 using the NPLF scale (N=1, P=2, L=3, F=4). Return ONLY valid JSON matching the schema provided.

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

## Scoring Rules
- total = arithmetic mean of D1-D8, rounded to 2 decimal places
- If a dimension has NO observable evidence in the file, score N(1). Do not infer capabilities not written.
- category must be one of: logic, security, structure, compliance, resilience, integration, portability, naming

## Verdict Rules
- PASS: total >= 3.5 AND 0 CRITICAL findings
- CONDITIONAL: total 2.5-3.49 OR any CRITICAL finding
- FAIL: total < 2.5

## Evidence Requirement
For each dimension D1-D8, include a rationale field (1 sentence) citing the specific section or line that justifies your score. Example: "d3_rationale": "Empty catch block at line 72 swallows all errors — no logging, no rethrow."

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

## Output Format
Respond with ONLY a JSON object. No markdown, no explanation, no code fences.

PROMPT_HEADER

  # Append JSON output schema (CRITICAL: prompt references it, must be present)
  if [[ -f "$SCHEMA_FILE" ]]; then
    echo "" >> "$prompt_file"
    echo "## Required Output JSON Schema" >> "$prompt_file"
    echo '```json' >> "$prompt_file"
    cat "$SCHEMA_FILE" >> "$prompt_file"
    echo '```' >> "$prompt_file"
  fi

  # Append glossary for standardized-specific terms
  cat >> "$prompt_file" <<'GLOSSARY'

## Glossary (standardized terms used in dimensions)
- **optional knowledge-store**: Internal knowledge base API (${AUDIT_PRO_STORE_URL:-disabled}). D5 checks if the file logs results to optional knowledge-store.
- **VK (Verification Key)**: A structured log emission confirming a step completed. Format: `[PROC] key: "value"`.
- **Enforcement Loop**: WHERE (trigger location) / WHEN (schedule) / HOW (violation detection) / CONNECT (dependencies) / VERIFY (checkpoint).
- **NPLF**: Scoring scale — N(1)=Not defined, P(2)=Partially, L(3)=Largely, F(4)=Fully defined.
- **Procedure**: A markdown SOP with §1-§7 sections (Problem, Procedure, optional knowledge-store, Enforcement, Dependencies, Metrics, Checklist).
- **Skill**: A SKILL.md file with YAML frontmatter + execution steps, invoked via slash command.

## Example Output (calibration)
```json
{
  "model": "gpt-5.4",
  "target": "example-procedure.md",
  "verdict": "CONDITIONAL",
  "nplf": {"d1": 3, "d2": 4, "d3": 2, "d4": 3, "d5": 1, "d6": 3, "d7": 2, "d8": 3, "total": 2.63, "d1_rationale": "All 6 sections present but §5 Dependencies missing version column", "d3_rationale": "Empty catch block at line 72 — no logging, no rethrow", "d5_rationale": "No optional knowledge-store section at all — scored N(1)"},
  "findings": [
    {"id": "F1", "severity": "HIGH", "file": "example.md", "line": 42, "category": "logic", "summary": "Enforcement loop missing VERIFY anchor", "fix": "Add VERIFY section with concrete checklist", "confidence": 85, "source": "gpt-5.4"}
  ]
}
```
GLOSSARY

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

  # Fallback: extract first { ... } block (perl for cross-platform PCRE support)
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
  local output_file="${OUTPUT_DIR}/codex-audit-${timestamp}.json"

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
    stderr_file=$(mktemp /tmp/codex-stderr-XXXXXXXXXXXX)
    if [[ -n "$timeout_cmd" ]]; then
      $timeout_cmd "${TIMEOUT}s" "$CODEX_BIN" exec \
        --model gpt-5.4 \
        --sandbox read-only \
        --ephemeral \
        --skip-git-repo-check \
        --output-schema "$SCHEMA_FILE" \
        -o "$output_file" \
        - < "$prompt_file" > /dev/null 2>"$stderr_file" || exit_code=$?
    else
      "$CODEX_BIN" exec \
        --model gpt-5.4 \
        --sandbox read-only \
        --ephemeral \
        --skip-git-repo-check \
        --output-schema "$SCHEMA_FILE" \
        -o "$output_file" \
        - < "$prompt_file" > /dev/null 2>"$stderr_file" || exit_code=$?
    fi
    # Log stderr for diagnostics
    if [[ -s "$stderr_file" ]]; then
      log "stderr: $(head -5 "$stderr_file")"
    fi

    case $exit_code in
      0)
        if validate_output "$output_file"; then
          log "SUCCESS: audit output at $output_file"
          echo "$output_file"
          return 0
        fi
        log "WARN: codex returned 0 but output invalid"
        ;;
      124)
        log "WARN: timeout after ${TIMEOUT}s"
        ;;
      *)
        log "WARN: codex exec failed with exit code $exit_code"
        # Check for auth error — use specific patterns to avoid false positives on "OpenAI" or "auth_mode"
        if grep -qiE "401|unauthorized|token.expired|auth.*failed|auth.*error" "$output_file" 2>/dev/null || grep -qiE "401|unauthorized|token.expired|auth.*failed|auth.*error" "$stderr_file" 2>/dev/null; then
          log "ERROR: auth error detected, attempting refresh"
          rm -f "$stderr_file"
          if ! check_auth_freshness; then
            log "ERROR: auth refresh failed, aborting"
            return 1
          fi
        fi
        ;;
    esac
    rm -f "$stderr_file"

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

  # Validate required args
  if [[ -z "$FILES" && -z "$PAYLOAD_FILE" ]]; then
    echo "Usage: $0 --files 'file1,file2' --tier STANDARD [--timeout 300]" >&2
    echo "       $0 --payload-file /path/to/sanitized.txt --tier STANDARD" >&2
    echo "       $0 --preflight" >&2
    exit 1
  fi

  # Ensure output dir
  mkdir -p "$OUTPUT_DIR"

  # Run preflight
  if ! preflight; then
    log "ABORT: preflight failed"
    exit 1
  fi

  # Create temp directory for all working files (single trap, clean exit)
  local tmpdir
  tmpdir=$(mktemp -d /tmp/codex-audit-XXXXXXXXXXXX)
  trap "rm -rf '$tmpdir'" EXIT

  # Sanitize payload if not pre-sanitized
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
  result_file=$(dispatch_with_retry "$prompt_file")
  local dispatch_exit=$?

  if [[ $dispatch_exit -ne 0 ]]; then
    log "DISPATCH FAILED"
    exit 1
  fi

  # Output the result file path
  echo "$result_file"
  log "DONE: findings at $result_file"
}

main
