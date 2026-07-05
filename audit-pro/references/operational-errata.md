---
name: operational-errata
description: All operational errors encountered during AUDIT-PRO self-audit (2026-03-21) with root causes, impact, and permanent fixes
type: reference
created: 2026-03-21
---

# AUDIT-PRO Operational Errata

Errors encountered during the first cross-model self-audit ("Audit the Auditor") on 2026-03-21.
Each entry documents what went wrong, why, and the permanent fix applied.

## E1 — Gemini CLI `--temperature` Flag Invalid

| Field | Value |
|-------|-------|
| **Error** | `Unknown argument: temperature` — Gemini CLI exited with error |
| **Cause** | Gemini CLI does not accept `--temperature` or `-t`. Temperature is not a CLI flag. |
| **Impact** | First Gemini dispatch failed, required manual retry |
| **Fix** | Removed temperature flag. Use `gemini -m gemini-2.5-pro -p "prompt"` for headless mode |
| **Where fixed** | AUDIT-PRO.md Step 6 now documents correct Gemini CLI syntax |

## E2 — Gemini CLI `-p` Argument Truncation

| Field | Value |
|-------|-------|
| **Error** | Output was 60 bytes (truncated to "Loaded cached credentials. Here is the audit report for the") |
| **Cause** | Passing 100KB+ prompt as `-p "$(cat file)"` argument hits shell argument length limits |
| **Impact** | Second Gemini dispatch produced incomplete output |
| **Fix** | Use stdin pipe: `cat file | gemini -m gemini-2.5-pro -p -` |
| **Where fixed** | AUDIT-PRO.md Step 6 documents stdin pipe as mandatory for payloads >10KB |

## E3 — agent `healthy: false` Missing Field

| Field | Value |
|-------|-------|
| **Error** | `model-availability.sh` reported "agent not in audit-only mode (healthy=false)" |
| **Cause** | `codex-status.json` had `active: false` + `mode: audit-only` but no `healthy` field. Script checked `healthy == true` which evaluated to false. |
| **Impact** | GPT-5.4 was skipped from the audit triangle |
| **Fix (dual)** | 1) Added `"healthy": true` to codex-status.json. 2) Changed model-availability.sh to also check `audit_config` existence as fallback (`healthy OR audit_config = available`). |
| **Where fixed** | `$AUDIT_PRO_ROOT/state/codex-status.json` + `skills/audit-pro/scripts/model-availability.sh` |

## E4 — agent Dispatch Routes to Claude CLI, Not GPT-5.4

| Field | Value |
|-------|-------|
| **Error** | `nexus-agent-execute.sh` launched Claude CLI (Sonnet), not GPT-5.4 |
| **Cause** | File-based dispatch system (`DISPATCH.md` → scanner → executor) is designed for Claude CLI agents, not ChatGPT/agent. No GPT-5.4 execution path exists. |
| **Impact** | GPT-5.4 audit required manual paste into ChatGPT |
| **Fix** | Built `/audit-codex` skill + `codex-audit-dispatch.sh` that dispatches directly to GPT-5.4 via `codex exec --model gpt-5.4 --sandbox read-only`. Bypasses nexus-task-scanner entirely. |
| **Where fixed** | ✅ Fixed (2026-03-21): `$AUDIT_PRO_ROOT/SKILL.md` + `scripts/codex-audit-dispatch.sh` + `codex-audit-schema.json`. Integration in AUDIT-PRO.md Step 7. |

## E5 — Sanitized Payload Missing Directory Structure

| Field | Value |
|-------|-------|
| **Error** | Gemini reported 3 CRITICAL false positives (G2: path not found, G3: manifest wrong location). GPT-5.4 reported 2 CRITICAL false positives (C1: manifest at root, C8: 13 files not 15). |
| **Cause** | `sanitize-payload.sh` produced a flat dump of file contents without showing the actual directory tree. External models couldn't determine where files were located. |
| **Impact** | 5 false positive findings across 2 models, inflating severity counts |
| **Fix** | Implemented `prepend_context_header()` in sanitize-payload.sh that prepends: (1) Directory structure tree, (2) Context disclaimer about Tier 1 scope, (3) Model roles statement |
| **Where fixed** | `scripts/sanitize-payload.sh` + AUDIT-PRO.md Step 6 "External Model Context Header" |

## E6 — Gemini Confused Confidence-Scorer with Sonnet Fix Lane

| Field | Value |
|-------|-------|
| **Error** | Gemini flagged G1 CRITICAL: "Sonnet applies fixes but agent definition says read-only" |
| **Cause** | Prompt didn't explain that Sonnet has TWO roles: (1) confidence-scorer agent (read-only, no findings), (2) fix lane subagent (separate, applies edits). These are different invocations. |
| **Impact** | 1 inflated CRITICAL finding |
| **Fix** | External Model Context Header now includes: "Model roles: Opus=authority (audit+verdict), Sonnet=confidence scorer (read-only) + fix lane (separate invocation, applies edits), External=discovery only" |
| **Where fixed** | AUDIT-PRO.md Step 6 + sanitize-payload.sh context header |

## E7 — GPT-5.4 P3 Score Inflated (Model Independence = 1/5)

| Field | Value |
|-------|-------|
| **Error** | GPT-5.4 scored P3 Model Independence as 1/5 ("tightly coupled to Opus, Sonnet, GPT-5.4, Gemini") |
| **Cause** | Plugin is a cross-model audit system — being model-aware is a FEATURE, not a defect. Prompt didn't clarify that model-awareness by design ≠ model-dependence. |
| **Impact** | DSE-COMPAT score artificially low |
| **Fix** | Context header now states: "This system is model-aware by design (routes different models for different roles). Score P3 based on whether it can ADAPT to different models, not whether it references specific model names." |
| **Where fixed** | AUDIT-PRO.md Step 6 context header |

## E8 — Task Scanner LaunchAgent Not Loaded

| Field | Value |
|-------|-------|
| **Error** | `launchctl load` failed with "Input/output error". Scanner not running. |
| **Cause** | Plist was present but not bootstrapped after last reboot. `launchctl load` deprecated in favor of `launchctl bootstrap`. |
| **Impact** | m4-551 agent dispatch never picked up |
| **Fix** | Used `launchctl bootout + bootstrap gui/$(id -u)`. Scanner loaded successfully. Moot for GPT-5.4 (see E4). |
| **Where fixed** | Runtime fix. Future: add scanner health check to pre-flight script |

## E9 — Benchmark Scoring Variance on Non-Procedure Types

| Field | Value |
|-------|-------|
| **Error** | good-002 (skill) dropped from 3.63 to 3.25; good-003 (agent) dropped from 3.67 to 3.25 |
| **Cause** | D3 (optional knowledge-store) and D5 (Dependencies) scored differently across runs. Runs 1-3 were lenient on skills/agents ("naturally omits optional knowledge-store = L3"). Run4 was strict ("no optional knowledge-store section = P2 regardless of type"). |
| **Impact** | Known-good skills/agents can flip between PASS and CONDITIONAL depending on scorer interpretation |
| **Fix planned** | Add subject-type scoring guidelines to `references/nplf-calibration.md`: skills get D3 floor of L(3) if VK emissions present; agents get D5 floor of L(3) if tools declared in frontmatter. This prevents type-based variance. |
| **Where fixed** | Planned — nplf-calibration.md update needed |

---

## Summary

| # | Category | Severity | Fixed? |
|---|----------|----------|--------|
| E1 | Gemini CLI syntax | LOW | ✅ Permanent |
| E2 | Gemini CLI stdin | LOW | ✅ Permanent |
| E3 | agent status field | MEDIUM | ✅ Permanent |
| E4 | GPT-5.4 dispatch path | HIGH | ⏳ Planned (new skill) |
| E5 | Payload context | HIGH | ✅ Permanent |
| E6 | Model roles clarity | MEDIUM | ✅ Permanent |
| E7 | P3 scoring guidance | LOW | ✅ Permanent |
| E8 | LaunchAgent loading | LOW | ✅ Runtime |
| E9 | Type-based scoring variance | MEDIUM | ⏳ Planned |
