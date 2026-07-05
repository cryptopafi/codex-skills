#!/bin/bash

# Audit Pro — Sanitize Payload Before Cross-Model Dispatch
# Strips secrets and machine-specific paths from audit content.
# Usage: sanitize-payload.sh [file]  OR  echo "..." | sanitize-payload.sh
# Output: sanitized content on stdout
# On error: exits 1 (caller should fallback to Opus-solo mode)

set -euo pipefail

# ─── prepend_context_header ────────────────────────────────────────────────
# Outputs a structured preamble for cross-model dispatch so external models
# understand what files were included, what was excluded, and what their role
# is. This prevents false-positive findings about "missing files" or
# "incomplete context."
#
# Usage: prepend_context_header [file1 file2 ...]
#   Pass the list of source file paths that are included in this payload.
#   If no files are passed, the directory structure block is omitted.
#   The header itself contains no secrets and is NOT run through sanitization.
prepend_context_header() {
  local files=("$@")

  echo "=== DIRECTORY STRUCTURE ==="
  if [[ ${#files[@]} -gt 0 ]]; then
    for f in "${files[@]}"; do
      # Normalize to relative-style path (replace HOME with ~)
      local rel_path
      rel_path=$(echo "$f" | sed -E "s|${HOME}|~|g")
      echo "  $rel_path"
    done
  else
    echo "  (no source files passed to sanitize-payload.sh)"
  fi
  echo ""

  echo "=== CONTEXT ==="
  echo "You received Tier 1 files only. Paths in plugin.json are relative to"
  echo "plugin root (.claude-plugin/). Do NOT flag missing files unless"
  echo "referenced within files you received. Model roles: Opus=authority,"
  echo "Sonnet=confidence+fix, External=discovery only."
  echo ""

  echo "=== FILES ==="
}

# ─── Read input ────────────────────────────────────────────────────────────
# SOURCE_FILES: optional env var — space-separated list of source file paths
# included in this payload. Used by prepend_context_header for the directory
# structure block. Set externally before calling this script if needed.
#   export SOURCE_FILES="/path/to/file1 /path/to/file2"
#   sanitize-payload.sh findings_draft.json
SOURCE_FILES_ARRAY=()
if [[ -n "${SOURCE_FILES:-}" ]]; then
  if [[ "${SOURCE_FILES_FORMAT:-}" == "newline" || "$SOURCE_FILES" == *$'
'* ]]; then
    while IFS= read -r source_file; do
      [[ -n "$source_file" ]] && SOURCE_FILES_ARRAY+=("$source_file")
    done <<< "$SOURCE_FILES"
  else
    IFS=' ' read -r -a SOURCE_FILES_ARRAY <<< "$SOURCE_FILES"
  fi
fi

if [[ $# -ge 1 ]] && [[ -f "$1" ]]; then
  INPUT=$(cat "$1")
elif [[ $# -eq 0 ]]; then
  INPUT=$(cat)
else
  echo "Error: argument '${1:-}' is not a readable file" >&2
  exit 1
fi

# ─── Secret pattern stripping ──────────────────────────────────────────────
# Handles KEY=value, KEY="value", KEY='value', KEY = value (with spaces),
# common HTTP auth headers, and multiline PEM private-key blocks. Patterns are
# case-insensitive where supported by the underlying tool.

SANITIZED="$INPUT"

# Multiline PEM private keys. Do this before line-oriented substitutions so the
# key body cannot survive after only the first line is redacted.
SANITIZED=$(printf '%s' "$SANITIZED" | perl -0pe \
  's/-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----/[REDACTED_PRIVATE_KEY]/gis')

# API_KEY / API_SECRET / API_TOKEN variants
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's/(API[_-]?KEY[[:space:]]*[=:][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\2/gI')

# SECRET variants (SECRET, SECRET_KEY, CLIENT_SECRET, etc.)
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's/([A-Z_]*SECRET[A-Z_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\2/gI')

# TOKEN variants (TOKEN, ACCESS_TOKEN, REFRESH_TOKEN, AUTH_TOKEN, BOT_TOKEN, etc.)
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's/([A-Z_]*TOKEN[A-Z_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\2/gI')

# PASSWORD variants
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's/([A-Z_]*PASSWORD[A-Z_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\2/gI')

# PRIVATE_KEY / PRIVATE_KEY_ID
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's/([A-Z_]*PRIVATE_KEY[A-Z_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\2/gI')

# Common HTTP and JSON credential shapes that do not necessarily include
# KEY/TOKEN/SECRET in the field name.
SANITIZED=$(printf '%s\n' "$SANITIZED" | sed -E \
  's/(Authorization[[:space:]]*:[[:space:]]*Bearer[[:space:]]+)[^[:space:]"'"'"',}]+/\1[REDACTED]/gI')
SANITIZED=$(printf '%s\n' "$SANITIZED" | sed -E \
  's/((x-api-key|apikey|api-key)[[:space:]]*[:=][[:space:]]*["'"'"']?)[^"'"'"',}[:space:]]{4,}(["'"'"']?)/\1[REDACTED]\3/gI')
SANITIZED=$(printf '%s\n' "$SANITIZED" | sed -E \
  's/(Cookie[[:space:]]*:[[:space:]]*)[^[:cntrl:]]+/\1[REDACTED]/gI')

# ─── Path normalization ────────────────────────────────────────────────────
# Replace $HOME with ~
HOME_ESCAPED=$(echo "$HOME" | sed 's/[\/&]/\\&/g')
SANITIZED=$(echo "$SANITIZED" | sed "s|${HOME_ESCAPED}|~|g")

# Replace literal /Users/<username>/ with ~/
SANITIZED=$(echo "$SANITIZED" | sed -E 's|/Users/[^/]+/|~/|g')

# Replace /home/<username>/ with ~/
SANITIZED=$(echo "$SANITIZED" | sed -E 's|/home/[^/]+/|~/|g')

# Redact SSH private-key path shapes after home normalization. Keep the fact
# that an SSH path existed, but do not expose filenames like id_ed25519/id_rsa.
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's#(~|\$HOME|/root)?/?\.ssh/(id_rsa|id_dsa|id_ecdsa|id_ed25519|[^[:space:]"'"'"']+\.pem)#[REDACTED_SSH_KEY_PATH]#g')
SANITIZED=$(echo "$SANITIZED" | sed -E \
  's#(~|\$HOME|/root)?/?\.ssh/(authorized_keys|known_hosts)#[REDACTED_SSH_PATH]#g')

# ─── Output ────────────────────────────────────────────────────────────────
# Prepend structural context header so external models know what they received.
if [[ ${#SOURCE_FILES_ARRAY[@]} -gt 0 ]]; then
  prepend_context_header "${SOURCE_FILES_ARRAY[@]}"
else
  prepend_context_header
fi
echo "$SANITIZED"
exit 0
