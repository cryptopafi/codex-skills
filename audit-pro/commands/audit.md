---
description: "Run a universal audit on any target — code, procedures, skills, plugins, architecture, config, prompts. Supports 9 audit types with NPLF scoring."
argument-hint: "<target> [--profile name] [--codex-only|--crossmodel|--claude-only|--glm-only|--gemini-only] [--tier LIGHT|STANDARD|DEEP] [--light] [--auto-fix] [--html]"
allowed-tools: Read, Grep, Glob, Bash(bash:*), Bash(git blame:*), Bash(git log:*), Bash(ls:*), Bash(wc:*)
---

# /audit — Audit Pro Entry Point

## Step 1: Load Core Procedure

Read `$AUDIT_PRO_ROOT/AUDIT-PRO.md` before doing anything else. The full 12-step procedura and all scoring rules live there.

The CLI selects GPT-6.2 Astra when the current CLI catalog offers the requested reasoning effort. It falls back to GPT-6 Astra at the same effort and reports the selection. An explicit `AUDIT_PRO_CODEX_MODEL` override is sent verbatim.

## Step 2: Parse Arguments

Arguments are passed as `$ARGUMENTS`. Parse them:

| Argument | Values | Effect |
|----------|--------|--------|
| `<target>` | path, dir, or keyword | Primary subject to audit |
| `--profile <name>` | name without extension | Load `$AUDIT_PRO_ROOT/profiles/<name>.local.md` |
| `--codex-only` | flag | Force Codex/GPT-6.2 Astra authority path only. Codex-only is the default for every target. External discovery requires an explicit flag and an approved scope. |
| `--crossmodel` | flag | Three-lane audit: Claude discovery + GLM 5.2 discovery + Codex/GPT-6.2 Astra final reconciliation. Fails closed if any required lane is unavailable. |
| `--claude-only` | flag | External Claude discovery report only; no final verdict authority unless later reconciled by Codex. |
| `--glm-only` | flag | External GLM 5.2 discovery report only; no final verdict authority unless later reconciled by Codex. |
| `--gemini-only` | flag | Deprecated compatibility alias for `--glm-only`; Gemini is never dispatched. |
| `--tier <tier>` | `LIGHT`, `STANDARD` (default), `DEEP` | Override auto-detected tier |
| `--auto-fix` | flag | Enable Ralph loop (auto on non-code, requires confirm on code). Works with `--light` too. |
| `--light` | flag | Single-pass Codex/GPT-6.2 Astra, no external discovery. Combinable with `--auto-fix` for fast convergence loop. |
| `--loop` | flag | **Shortcut** for `--light --auto-fix`. Fast audit + fix convergence loop. |
| `--html` | flag | Generate HTML report after markdown report |
| `--export openclaw` | legacy flag | Deprecated. OpenClaw export was an external wrapper path and is not bundled in portable Hermes audit-pro. |

If `<target>` is missing, ask the user to provide one before proceeding.

## Step 3: Route to §2 Procedura

Follow §2 Steps 1–12 in `AUDIT-PRO.md` exactly. The routing summary:

| Step | What |
|------|------|
| 1 | RESOLVE target → files, lines, subject type |
| 2 | LOAD profile or defaults |
| 3 | CLASSIFY tier + DSE auto-detect |
| 4 | ROUTE → select agents by subject type + model by scope |
| 5 | PRE-FLIGHT → check model availability (fallback chain per §8) |
| 6 | SANITIZE → strip secrets if cross-model dispatch |
| 7 | EXECUTE agents (parallel where safe) |
| 8 | CONFIDENCE PASS → filter findings < 70 |
| 9 | SCORE → NPLF + DSE + per-dimension blockers + pass_rate% |
| 10 | EXECUTIVE SUMMARY → score + top 3 problems + top 3 quick wins |
| 11 | VERDICT → PASS ≥3.5 / CONDITIONAL / FAIL |
| 12 | LOOP if CONDITIONAL/FAIL (see below) |

## Step 4: Cross-Model Dispatch (`--crossmodel`, `--claude-only`, `--glm-only`)

When `--crossmodel` is specified:

1. Sanitize payload via `$AUDIT_PRO_ROOT/scripts/sanitize-payload.sh` before external dispatch where applicable.
2. Dispatch sequentially:
   - **Claude CLI Opus 4.8**: `bash $AUDIT_PRO_ROOT/scripts/claude-opus-audit-dispatch.sh --files "..." --tier STANDARD --timeout 300`
   - **GLM 5.2**: `bash $AUDIT_PRO_ROOT/scripts/glm-audit-dispatch.sh --files "..." --tier STANDARD --timeout 300`
   Both scripts handle their own auth checks, retries with exponential backoff, and output validation. If either fails, the cross-model audit fails closed with a `.failed.md` report.
3. Merge external findings: dedup by `file:line` — same category → keep higher severity; different categories → keep both
4. Run Codex/GPT-6.2 Astra as final reconciler and verdict authority. External findings are discovery only.
5. Codex reconciliation begins with external findings as seed input and must CONFIRM / UPGRADE / DOWNGRADE / DISMISS each material finding.
6. No Ralph loop on external models themselves — they are one-shot only (Design Decision 13 — no Ralph loop on external models)

## Step 5: Ralph Loop (--auto-fix or CONDITIONAL/FAIL result)

The Stop hook at `$AUDIT_PRO_ROOT/scripts/ralph-audit-loop.sh` handles iteration automatically for non-code targets.

- **Non-code targets**: auto-iterate where supported (audit → fix → converge)
- **Code targets**: pause and ask Pafi for confirmation before each iteration
- Convergence: NPLF ≥ 3.5 AND 0 critical AND 0 high → EXIT PASS
- Plateau: |score_new − score_prev| < 0.1 → EXIT
- Max iterations: 3 (or profile override) → EXIT

## Step 6: Output Format

Always produce the standard markdown report structure:

```
## EXECUTIVE SUMMARY
Score: X.XX/4.0 | Verdict: PASS/CONDITIONAL/FAIL
Top 3 problems: ...
Top 3 quick wins: ...
Estimated impact: ...

## FINDINGS
[F1] CRITICAL — ...
...

## NPLF Core Dimensions
| Dimension | Score | Evidence |
...

## DSE SCORES (if active)
...

## VERDICT
PASS/CONDITIONAL/FAIL [flags: PORTABILITY-WARNING, BP-WARNING, PARTIAL-AUDIT, BLOCKER-UNCHECKED]
```

**If `--html`**: after the markdown report, generate an HTML report using the `publish_html()` pattern — full report, self-contained, no external dependencies.

**If `--export openclaw`**: emit `[LEGACY-EXPORT-UNAVAILABLE]` unless an external OpenClaw translation wrapper path is explicitly configured via `AUDIT_PRO_OPENCLAW_WRAPPER`. The portable Hermes audit-pro package does not bundle that legacy wrapper.

## Step 7: optional knowledge-store Logging

After every audit, log to optional knowledge-store with fields: `target`, `audit_type`, `score`, `verdict`, `findings_count`, `profile`, `mode`, `timestamp`, `delta_vs_previous` (if prior audit exists for same target). See §3 in `AUDIT-PRO.md`.
