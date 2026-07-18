# Anti-Patterns — Audit Pro System

**Source**: Audit Pro Plan §9 (replicated-roaming-lark.md) + FORGE-AUDIT v1.7 Known Failure Modes
**Purpose**: Explicit list of things the Audit Pro system must NEVER do. Each anti-pattern has a name, why it matters, what happens if violated, and how to detect the violation.

Agents must include a "Do NOT" section with at least 3 items from this list in their agent .md files.

---

## AP-001 — Confidence or Fix Lane Produces Findings or Verdicts

**Name**: `sonnet-finding-authority`

**Rule**: NEVER let a confidence-scoring or fix-only pass create findings or the final verdict.

**Why**: A secondary pass has a narrow contract and lacks authority to expand the finding set or decide acceptance. Mixing roles makes provenance and verdict ownership unverifiable.

**What happens if violated**: Findings may be incomplete, verdicts inflated (false PASS). A production system may be approved with undetected critical issues.

**How to detect violation**: Compare findings before and after confidence scoring. Any new finding, severity mutation, or final verdict produced outside the Codex authority pass is a violation.

**Correct behavior**: The Codex confidence pass only scores existing findings. An authorized fix lane may apply bounded fixes, but Codex re-audits and owns all final findings and the verdict.

**DEGRADED clarification:** If Codex final authority is unavailable or times out, discovery lanes do not substitute. The wrapper writes a failed report and issues no final verdict.

---

## AP-002 — Skip Confidence Pass

**Name**: `skip-confidence-pass`

**Rule**: NEVER skip the confidence pass (Step 8 of the 12-step flow).

**Why**: Without confidence filtering, noisy low-confidence findings inflate the finding count, make reports harder to act on, and damage trust in the audit system. A report with 20 findings where 8 are below threshold wastes the recipient's time.

**What happens if violated**: Low-quality findings reach the report. Recipients learn to ignore findings. Over time, the audit system stops being useful (boy-who-cried-wolf effect).

**How to detect violation**: Check if every finding in the report has a `confidence` field ≥ the profile's `confidence_threshold`. If findings without confidence scores appear, or if findings below threshold appear in the report body, the confidence pass was skipped.

**Correct behavior**: Codex runs an internal confidence pass after collecting findings. Findings below threshold move to `suppressed_findings` metadata and do not appear in the main report.

---

## AP-003 — Treat External Model Verdict as Authoritative

**Name**: `external-model-verdict-authority`

**Rule**: NEVER treat an external model verdict (Claude or GLM 5.2) as authoritative.

**Why**: External models run one-shot without full system context. Their findings are discovery inputs — useful signal, not ground truth.

**What happens if violated**: A GPT-5.4 finding about a "missing validation" that is actually handled by an upstream component may be reported as a CRITICAL finding, causing wasted fix effort or incorrect FAIL verdict.

**How to detect violation**: External findings stay pending until Codex verifies them. Any external finding marked confirmed without Codex review, or any final verdict copied directly from external output, is a violation.

**Correct behavior**: External models (Claude, GLM 5.2) run one-shot → findings go to `external_findings` → Codex audits independently and CONFIRMS, UPGRADES, DOWNGRADES, or DISMISSES each external finding → combined findings go through confidence pass.

---

## AP-004 — Delete Old Skill Before New is Verified

**Name**: `premature-skill-deletion`

**Rule**: NEVER delete the old skill before the new one is verified working.

**Why**: If the new skill/command fails to route correctly after plugin installation, and the old skill has been deleted, there is no fallback. The audit capability is completely broken until the new skill is debugged.

**What happens if violated**: `/audit` stops working. No fallback. Users trigger audit and get "skill not found" or wrong behavior. Recovery requires manually restoring the old skill from git.

**How to detect violation**: Check the implementation order — Step 3b explicitly requires: "Verify `/audit` works THEN delete old `legacy source skill`". If the deletion happens before the verification VK, violation.

**Correct behavior**: Build new plugin → install → restart Claude Code → verify `/audit` routes through new `commands/audit.md` and produces a valid output → ONLY THEN delete old skill.

---

## AP-005 — Audit Without Profile

**Name**: `profileless-audit`

**Rule**: NEVER run an audit without loading a profile (Step 2 of the 12-step flow).

**Why**: Without a profile, the audit uses no domain-specific critical patterns, no emphasis dimensions, no false-positive categories, and no per-dimension blockers. The result is a generic audit that may miss domain-critical issues entirely (this is exactly what FORGE-AUDIT FM-4 and FM-5 documented — generic audit passing domain-specific failures).

**What happens if violated**: Domain-specific issues go undetected. SEO audits miss keyword stuffing. Compliance audits miss GDPR violations. external runtime audits miss hardcoded paths. Verdicts are inflated.

**How to detect violation**: Check Step 2 in the audit log — was a profile loaded? If `profile: null` or profile not in state file, violation. If `profile: default` and the subject clearly belongs to a specialized domain (code, compliance, etc.), this is a judgment call — flag for review.

**Correct behavior**: Always load a profile before executing agents. If no specialized profile matches, `default.local.md` is still loaded explicitly. Profile loading is logged in state file.

---

## AP-006 — Cross-Model Dispatch Without Sanitize

**Name**: `unsanitized-cross-model`

**Rule**: NEVER dispatch to external models without sanitizing the payload first (Step 6 of the 12-step flow).

**Why**: External models (Claude, GLM 5.2) are outside the local trust boundary. Sending unsanitized payloads risks leaking secrets, personal data, or internal architecture.

**What happens if violated**: Secrets in the audit target (e.g., a `.env` file, a config with inline API keys) get sent to OpenAI or Google infrastructure. This is a SEC-H-001 violation.

**How to detect violation**: Check `sanitize-payload.sh` execution in Step 6. If cross-model dispatch happens before sanitized output is confirmed, or continues after sanitization fails, it is a violation.

**Correct behavior**: `sanitize-payload.sh` runs → strips secrets → outputs sanitized payload. If sanitize fails, cross-model mode fails closed and writes a `.failed.md` report; an explicit later `--codex-only` invocation is a separate user/runtime decision.

---

## AP-007 — Report Findings Below Threshold

**Name**: `below-threshold-reporting`

**Rule**: NEVER report findings below the confidence threshold in the main report body.

**Why**: Low-confidence findings are not reliable enough to act on. Including them in the report body makes it harder to prioritize the real issues. Recipients learn to ignore the bottom half of findings, which means real high-confidence findings also get ignored.

**What happens if violated**: Report noise increases. Action rate on findings decreases. The audit system becomes a "check the box" exercise rather than a useful quality gate.

**How to detect violation**: Count findings in `findings[]` array — all should have `confidence >= profile.confidence_threshold`. Any finding below threshold in the main report body = violation. Suppressed findings should only appear in `suppressed_findings` metadata.

**Correct behavior**: Confidence pass moves below-threshold findings to `suppressed_findings`. Executive summary includes suppressed count. Main report body only contains above-threshold findings.

---

## AP-008 — Auto-Fix Code Without Confirmation

**Name**: `auto-fix-code`

**Rule**: NEVER auto-fix code in the Ralph loop without Pafi confirmation.

**Why**: Code fixes can introduce regressions, change intended behavior, or create new security issues. Unlike document fixes (update a reference, correct a path), code fixes have execution consequences. Design decision D3: "Manual+confirm on code, auto on rest."

**What happens if violated**: A fix lane changes code semantics without approval, potentially introducing a regression that a later score obscures.

**How to detect violation**: Check `auto_loop` setting in the loaded profile. For code audits, even if `auto_loop: true`, the loop must pause and check for Pafi confirmation flag before applying fixes. If `target_type: code` and loop continues without confirmation check in state file, violation.

**Correct behavior**: Code audit reaches CONDITIONAL/FAIL → loop pauses → outputs finding list → asks Pafi to confirm fixes → the authorized fix lane applies them → Codex re-audits. Confirmation is recorded in state.

---

## AP-009 — Self-Audit at DEEP

**Name**: `self-audit-deep`

**Rule**: NEVER perform DEEP tier audit without external research validation (optional knowledge-store + web search at Pas 5).

**Why**: DEEP tier includes D7 Adequacy and D8 Maintainability. Evaluating adequacy requires current external context; a model evaluating only from its prior knowledge is circular validation.

**What happens if violated**: D7 is scored from potentially stale prior knowledge and can overrate an isolated design.

**How to detect violation**: Check audit log for Pas 5 gate VK. One of these must be present before scoring D7/D8:
- `🔍 [AUDIT-RESEARCH] subject: "X" | cortex: N hits | external: N sources | findings: N`
- `⚠️ [AUDIT-RESEARCH] skip: {valid reason}`
No VK of either type = violation.

**Correct behavior**: DEEP tier → Pas 5 executes (optional knowledge-store search + web/Brave search for external best practices) → findings inform D7/D8 scoring → gate VK emitted → Pas 6 proceeds.

---

## AP-010 — Skip Enforcement Loop Check

**Name**: `skip-enforcement-loop-check`

**Rule**: NEVER complete an audit without checking the enforcement loop presence (D1/D3 in FORGE procedures).

**Why**: The enforcement loop (WHERE/WHEN/HOW/CONNECT/VERIFY) is what makes a procedure actionable vs theoretical. A procedure with no enforcement loop is documented intent, not operational. FORGE-AUDIT was built specifically to catch this gap. Skipping the check defeats the core purpose of the audit.

**What happens if violated**: Procedures without enforcement loops get PASS verdicts. They become "shelf-ware" — written, filed, never executed. The quality gate that prevents this from happening is the audit, and if the audit skips this check, the entire quality assurance loop is broken.

**How to detect violation**: For procedure audits, D1 Completeness scoring must include explicit check: "§4 Enforcement Loop: WHERE present? WHEN present? HOW present? CONNECT present? VERIFY present?" If D1 scoring note doesn't mention enforcement loop check, the check was skipped.

**Correct behavior**: D1 Completeness for any FORGE procedure explicitly checks §4 Enforcement Loop as a required section. Missing WHERE/WHEN/HOW/CONNECT/VERIFY each counts as a gap against D1. Missing entire §4 = D1 drops to P or N.
