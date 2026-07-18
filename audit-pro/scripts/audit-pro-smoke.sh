#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
export AUDIT_PRO_ROOT

echo "AUDIT_PRO_ROOT=$AUDIT_PRO_ROOT"
test -f "$AUDIT_PRO_ROOT/SKILL.md"
test -f "$AUDIT_PRO_ROOT/AUDIT-PRO.md"
test -f "$AUDIT_PRO_ROOT/commands/audit.md"
test -f "$AUDIT_PRO_ROOT/profiles/default.local.md"
test -d "$AUDIT_PRO_ROOT/references"
test -f "$AUDIT_PRO_ROOT/references/false-positive-categories.md"
test -f "$AUDIT_PRO_ROOT/references/nplf-calibration.md"
test -f "$AUDIT_PRO_ROOT/references/dse-registry.md"
mkdir -p "$AUDIT_PRO_ROOT/state" "$AUDIT_PRO_ROOT/output/pending"
test -d "$AUDIT_PRO_ROOT/state"
test -d "$AUDIT_PRO_ROOT/output/pending"
test -f "$AUDIT_PRO_ROOT/scripts/legacy/README.md"
test -f "$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh"
test -f "$AUDIT_PRO_ROOT/scripts/ralph-audit-loop.sh"
test -f "$AUDIT_PRO_ROOT/scripts/glm-audit-dispatch.sh"
test -x "$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh"
test -x "$AUDIT_PRO_ROOT/scripts/glm-audit-dispatch.sh"

# Package hygiene: no runtime bytecode artifacts in portable skill package.
if find "$AUDIT_PRO_ROOT" -type d -name __pycache__ | grep -q .; then
  echo "runtime __pycache__ artifact found in audit-pro skill" >&2
  exit 1
fi

# Boundary Rule: active execution paths must not contain hardcoded source-system dotdirs.
if grep -RInE '(^|[[:space:]/])\.(nexus|codex|claude|openclaw)(/|[[:space:]]|$)' \
  "$AUDIT_PRO_ROOT/scripts" "$AUDIT_PRO_ROOT/commands" "$AUDIT_PRO_ROOT/profiles" "$AUDIT_PRO_ROOT/references" \
  --exclude-dir=legacy; then
  echo "Boundary Rule violation: active path references source-system dotdir" >&2
  exit 1
fi

bash -n "$AUDIT_PRO_ROOT"/scripts/*.sh
if compgen -G "$AUDIT_PRO_ROOT/scripts/legacy/*.sh" >/dev/null; then
  bash -n "$AUDIT_PRO_ROOT"/scripts/legacy/*.sh
fi
PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/audit-pro-pycache" python3 -m py_compile "$AUDIT_PRO_ROOT/scripts/audit-discover.py"
rm -rf "$AUDIT_PRO_ROOT/scripts/__pycache__" "${TMPDIR:-/tmp}/audit-pro-pycache"

SANITIZE_INPUT="${TMPDIR:-/tmp}/audit-pro-sanitize-input.txt"
cat >"$SANITIZE_INPUT" <<'EOF'
API_KEY=secret-value
TOKEN=abc12345
Authorization: Bearer sk-live-secret123456
Cookie: sessionid=sensitive-cookie
x-api-key: header-secret
PRIVATE_KEY="-----BEGIN PRIVATE KEY-----
private-body-line
-----END PRIVATE KEY-----"
path=/home/pafi/private/file.txt
key=/home/pafi/.ssh/id_ed25519
known=/home/pafi/.ssh/known_hosts
EOF
"$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh" "$SANITIZE_INPUT" >"${TMPDIR:-/tmp}/audit-pro-sanitize-smoke.txt"

if grep -qE 'secret-value|abc12345|sk-live-secret123456|sensitive-cookie|header-secret|private-body-line|BEGIN PRIVATE KEY|END PRIVATE KEY|id_ed25519|known_hosts' "${TMPDIR:-/tmp}/audit-pro-sanitize-smoke.txt"; then
  echo "sanitize failed to redact secret or ssh path shape" >&2
  exit 1
fi
if ! grep -q 'REDACTED_SSH_KEY_PATH' "${TMPDIR:-/tmp}/audit-pro-sanitize-smoke.txt"; then
  echo "sanitize did not emit ssh key path placeholder" >&2
  exit 1
fi

"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --dry-run >"${TMPDIR:-/tmp}/audit-pro-dry-run.txt"
if ! grep -q 'Mode:[[:space:]]*codex' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to codex mode" >&2
  exit 1
fi
if ! grep -q 'Codex model:[[:space:]]*gpt-5.6-sol' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to gpt-5.6-sol" >&2
  exit 1
fi
if ! grep -q 'Codex reasoning:[[:space:]]*max' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to max reasoning" >&2
  exit 1
fi
if grep -q '/audit ' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run leaked slash-command dispatch in portable mode" >&2
  exit 1
fi

"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/scripts/model-availability.sh" --dry-run >"${TMPDIR:-/tmp}/audit-pro-auto-route.txt"
if ! grep -q 'Mode:[[:space:]]*crossmodel' "${TMPDIR:-/tmp}/audit-pro-auto-route.txt"; then
  echo "bash target did not auto-route to crossmodel" >&2
  exit 1
fi

"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --glm-only --dry-run >"${TMPDIR:-/tmp}/audit-pro-glm-dry-run.txt"
if ! grep -q 'Mode:[[:space:]]*glm' "${TMPDIR:-/tmp}/audit-pro-glm-dry-run.txt"; then
  echo "audit-pro --glm-only did not select GLM mode" >&2
  exit 1
fi
"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --gemini-only --dry-run >"${TMPDIR:-/tmp}/audit-pro-gemini-alias.txt" 2>&1
if ! grep -q 'Mode:[[:space:]]*glm' "${TMPDIR:-/tmp}/audit-pro-gemini-alias.txt"; then
  echo "retired --gemini-only alias did not route to GLM" >&2
  exit 1
fi
if rg -n 'GEMINI_BIN|gemini-audit-dispatch' \
  "$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/scripts/model-availability.sh"; then
  echo "retired Gemini execution reference remains in active routing" >&2
  exit 1
fi

echo "AUDIT_PRO_SMOKE PASS"
