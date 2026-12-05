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

# The CLI catalog can differ from the desktop model catalog; keep this smoke offline.
catalog_dir=$(mktemp -d "${TMPDIR:-/tmp}/audit-pro-catalog.XXXXXX")
trap 'rm -rf "$catalog_dir"' EXIT
export CODEX_BIN="$catalog_dir/codex"
cat >"$CODEX_BIN" <<'CATALOG_STUB'
#!/usr/bin/env bash
[[ "$*" == "debug models" ]] || exit 1
printf '%s\n' "$AUDIT_TEST_CATALOG"
CATALOG_STUB
chmod +x "$CODEX_BIN"
unset AUDIT_PRO_CODEX_MODEL AUDIT_PRO_CODEX_REASONING_EFFORT
astra62='{"slug":"gpt-6.2-astra","visibility":"list","supported_reasoning_levels":[{"effort":"high"}]}'
astra6='{"slug":"gpt-6-astra","visibility":"list","supported_reasoning_levels":[{"effort":"high"}]}'
export AUDIT_TEST_CATALOG="{\"models\":[$astra6,$astra62]}"

"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --dry-run >"${TMPDIR:-/tmp}/audit-pro-dry-run.txt"
if ! grep -q 'Mode:[[:space:]]*codex' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to codex mode" >&2
  exit 1
fi
if ! grep -q 'Codex model:[[:space:]]*gpt-6[.]2-astra$' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to gpt-6.2-astra" >&2
  exit 1
fi
if ! grep -q 'Codex reasoning:[[:space:]]*high$' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run did not default to high reasoning" >&2
  exit 1
fi
AUDIT_TEST_CATALOG="{\"models\":[$astra6]}" "$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --dry-run >"$catalog_dir/fallback" 2>"$catalog_dir/diagnostic"
grep -q 'Codex model:[[:space:]]*gpt-6-astra$' "$catalog_dir/fallback"
grep -q 'gpt-6.2-astra is unavailable' "$catalog_dir/diagnostic"
if AUDIT_TEST_CATALOG='{"models":[]}' "$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --crossmodel --dry-run >"$catalog_dir/missing" 2>&1; then
  echo "missing Astra models did not block the authority route" >&2
  exit 1
fi
grep -q 'offers neither' "$catalog_dir/missing"
# The portable runtime also honors a caller-selected model and reasoning effort.
AUDIT_PRO_CODEX_MODEL=gpt-6.2-sol AUDIT_PRO_CODEX_REASONING_EFFORT=medium \
  "$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --dry-run >"${TMPDIR:-/tmp}/audit-pro-override.txt"
grep -q 'Codex model:[[:space:]]*gpt-6[.]2-sol$' "${TMPDIR:-/tmp}/audit-pro-override.txt"
grep -q 'Codex reasoning:[[:space:]]*medium$' "${TMPDIR:-/tmp}/audit-pro-override.txt"

if grep -q '/audit ' "${TMPDIR:-/tmp}/audit-pro-dry-run.txt"; then
  echo "audit-pro dry-run leaked slash-command dispatch in portable mode" >&2
  exit 1
fi

for target in "$AUDIT_PRO_ROOT" "$AUDIT_PRO_ROOT/scripts/model-availability.sh"; do
  "$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$target" --dry-run >"${TMPDIR:-/tmp}/audit-pro-auto-route.txt"
  grep -q 'Mode:[[:space:]]*codex$' "${TMPDIR:-/tmp}/audit-pro-auto-route.txt"
done
"$AUDIT_PRO_ROOT/scripts/audit-pro.sh" "$AUDIT_PRO_ROOT/SKILL.md" --crossmodel --dry-run >"${TMPDIR:-/tmp}/audit-pro-crossmodel.txt"
grep -q 'Mode:[[:space:]]*crossmodel$' "${TMPDIR:-/tmp}/audit-pro-crossmodel.txt"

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
