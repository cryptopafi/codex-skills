---
name: audit-pro
description: "Portable Audit Pro workflow for Codex/Hermes. Use for '/audit-pro', '/audit', 'audit this', 'review this code', 'check this procedure', or any NPLF quality gate across code, procedures, skills, plugins, config, prompts, and architecture. Self-contained: uses bundled procedure, references, profiles, and scripts under this skill folder. External stores/exporters are optional and disabled unless explicitly configured."
metadata:
  model: gpt-5.6-sol
  reasoning_effort: max
  argument-hint: "<target> [--profile <name>] [--codex-only|--crossmodel|--claude-only|--gemini-only] [--tier LIGHT|STANDARD|DEEP] [--light] [--loop] [--auto-fix] [--html]"
  version: "1.3.2"
---

# Audit Pro

This is the portable Codex/Hermes install of Audit Pro. It must run from its own skill folder and must not depend on source-system project paths.

Audit Pro is Codex-native in this portable Codex/Hermes install: Codex CLI with `gpt-5.6-sol` at `max` reasoning is the default audit authority for normal, light, and single-authority audits. Optional cross-model discovery uses Claude CLI and Gemini CLI as discovery lanes only; Codex/GPT-5.6 Sol remains the final reconciler and verdict authority.

## Skill Root

Resolve the skill root from the location of this `SKILL.md`.

Expected install path patterns:

- Codex agents skill: `$HOME/.agents/skills/audit-pro`
- Codex local skill: `$HOME/.codex/skills/audit-pro`
- Hermes main: `$HOME/.hermes/skills/audit-pro`
- Hermes pilot: `$HOME/hermes-pilot/data/skills/audit-pro`

These install paths are documentation examples only. Active scripts must resolve runtime paths from `AUDIT_PRO_ROOT` and must not hardcode one runtime's dot-directories.

For shell scripts, set or infer:

```bash
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"  # for scripts directly under scripts/
```

Scripts nested deeper than `scripts/` must resolve from their own depth or require `AUDIT_PRO_ROOT` to be exported by the caller.

## Bundled Files

- `AUDIT-PRO.md` — core procedure and scoring rules.
- `commands/audit.md` — slash-command reference.
- `profiles/*.local.md` — portable profile defaults.
- `references/*.md` — calibration, DSE registry, anti-patterns, false positives.
- `scripts/*.sh` and `scripts/*.py` — optional local helpers.
- `output/` and `state/` — local runtime output.

## Execution

1. Read `AUDIT-PRO.md`.
2. Resolve the target file/directory from the user request.
3. Load `profiles/default.local.md` unless `--profile <name>` is provided.
4. Classify target type and audit tier.
5. Run the audit using the bundled procedure and references.
6. Write reports under `output/`.
7. Write loop/runtime state under `state/`.

If `output/` or `state/` is unavailable in a restricted runtime, return the markdown report inline and mark artifact persistence as skipped rather than silently failing.

Optional external stores/exporters are disabled by default. Normal execution is Codex-native and does not require Claude CLI. Cross-model dispatch is explicit via `--crossmodel` and requires three distinct lanes: Claude discovery, Gemini discovery, and Codex/GPT-5.6 Sol reconciliation. Configure binaries and optional stores via:

- `AUDIT_PRO_STORE_URL` for a knowledge-store endpoint.
- `AUDIT_PRO_EXPORT_DIR` for external report export.
- `AUDIT_PRO_CODEX_MODEL` for the Codex authority model, default `gpt-5.6-sol`.
- `AUDIT_PRO_CODEX_REASONING_EFFORT` for the authority reasoning level, default `max`.
- `CODEX_BIN` for the Codex CLI binary.
- `CLAUDE_BIN` or `GEMINI_BIN` for optional external model dispatch scripts.

## Smoke Checks

The smoke script validates structure, shell/Python syntax, sanitizer redaction behavior, SSH path-shape redaction, portable-mode dry run, and required runtime scaffold directories.

```bash
AUDIT_PRO_ROOT="${AUDIT_PRO_ROOT:-$HOME/.agents/skills/audit-pro}"
bash "$AUDIT_PRO_ROOT/scripts/audit-pro-smoke.sh"
bash -n "$AUDIT_PRO_ROOT/scripts/"*.sh
PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/audit-pro-pycache" python3 -m py_compile "$AUDIT_PRO_ROOT/scripts/audit-discover.py"
```

## Boundary Rule

This skill is portable only if active execution paths do not contain hardcoded `.nexus`, `.codex`, `.claude`, or `.openclaw` paths. Provenance text in old references should not be used as runtime instruction.
