# False Positive Categories — Audit Pro

**Source**: Based on Code Review plugin patterns + FORGE-AUDIT experience
**Purpose**: Before reporting any finding, check it against these six categories. A finding that fits any category should be suppressed (not reported) or downgraded (reported at INFO level, not as a finding that affects the verdict). This reduces noise and increases trust in the findings that ARE reported.

**Rule**: Confidence-scorer applies this check as part of the confidence pass (§2 Step 8). Any finding below confidence threshold (profile setting, default 70) AND fitting a false-positive category → suppressed, logged in audit metadata as `suppressed_count`.

---

## Category 1 — Pre-Existing Issue

**Name**: `pre-existing`

**Description**: The issue exists in the codebase/document but was NOT introduced by the current change being audited. It predates this session.

**How to detect**:
- Check git blame or session context: was this file/section modified in the current session?
- If the issue is in a part of the file that was not touched in this audit scope, it is pre-existing.
- For procedure audits: check the Changelog — is this gap present since v1.0 and never flagged before?
- Ask: "Would this have been raised if we were auditing the full file instead of the diff?"

**Example**: Auditing a agent delivery that adds 50 lines to `relay.ts`. The auditor flags a security issue in `handleMessage()` function. Git blame shows `handleMessage()` was written 3 weeks ago and not touched in this delivery. → Pre-existing, suppress from this audit's findings.

**When to still report**: If the pre-existing issue is a CRITICAL security finding or HARD rule violation — report it with `[PRE-EXISTING]` tag so it is tracked, but do not let it affect the current delivery's verdict.

---

## Category 2 — Linter/Typechecker-Handled

**Name**: `linter-handled`

**Description**: The issue is already caught and enforced by CI, linter, typechecker, or automated tooling. Raising it manually adds noise without adding value — the tooling will catch it before it ships.

**How to detect**:
- Is this a type error that TypeScript would catch at compile time?
- Is this a style violation that ESLint/Prettier is configured to enforce?
- Is there a pre-commit hook or CI check that catches this category?
- Is this a Python mypy issue, a flake8 warning, or a similar automated-tool concern?

**Example**: Auditing a Python script. Auditor flags `variable_name: str` has no type annotation on a function parameter. Project has mypy in CI with `--strict`. → Linter-handled, suppress. The CI will catch it and the developer will fix it before merge.

**When to still report**: If the tooling is known to be misconfigured, disabled, or bypassed for this file (e.g., `# type: ignore` everywhere, CI is broken). Then the issue escapes the safety net and should be reported.

---

## Category 3 — Intentional Pattern

**Name**: `intentional`

**Description**: The pattern appears problematic but is a confirmed intentional design decision, documented via git blame comment, explicit code comment, architecture decision record, or documented in the procedure.

**How to detect**:
- Is there a comment explaining why this pattern is used? (e.g., `// intentionally using eval() in sandboxed context`)
- Is there an architecture decision record or design note?
- Does a SOUL.md or procedure explain this as a deliberate choice?
- For standardized: is this pattern documented in a HARD rule or standard configuration?

**Example**: Auditing `sanitize-payload.sh`. Auditor flags that the script uses `eval` to construct a command dynamically. Comment in the script: `# eval is intentional here — input is sanitized 3 lines above and we control all substitution values`. → Intentional, suppress. The pattern is acknowledged and the mitigation is present.

**When to still report**: If the "intentional" justification is weak (no documented mitigation for the risk), report as LOW finding with `[CLAIMED-INTENTIONAL: verify mitigation]` tag.

---

## Category 4 — Pedantic Nitpick

**Name**: `pedantic-nitpick`

**Description**: The issue is real but so minor that a senior engineer reviewing the PR would not raise it. It does not affect correctness, security, maintainability, or clarity in any meaningful way.

**How to detect**:
- Would a senior engineer reviewing this in a PR meeting say "this is fine"?
- Is the improvement purely cosmetic with zero functional difference?
- Is it a naming preference where both options are equally readable?
- Is the effort to fix it greater than the value it provides?

**Example**: Auditing a bash script. Auditor flags that the function is named `check_status` instead of `check-status` (underscores vs hyphens in bash). Both are valid bash. Project has no naming convention for internal functions. → Pedantic nitpick, suppress.

**When to still report**: If the project has an explicit naming convention (in CLAUDE.md, linter config, or procedure) that is violated, it is no longer a nitpick — it becomes a D5 Consistency finding.

---

## Category 5 — Lint-Ignore Commented

**Name**: `lint-ignore-commented`

**Description**: The issue has been explicitly silenced with a lint-ignore directive, type: ignore, eslint-disable, or similar. The suppression is deliberate and visible in the code.

**How to detect**:
- Is there `# type: ignore`, `# noqa`, `// eslint-disable`, `// @ts-ignore`, or similar immediately before/on the flagged line?
- Was the suppression added intentionally (not bulk-applied by a script)?

**Example**: Auditing a TypeScript file. Auditor flags `any` type usage. The line has `// @ts-ignore — third-party library type is broken, tracked in issue #142`. → Lint-ignore commented, suppress. The developer acknowledged the issue and has a tracking ticket.

**When to still report**: If the lint-ignore directive is applied to an entire file or large block (bulk suppression) rather than a specific line, this may indicate systemic avoidance rather than intentional single-case exceptions. Report the bulk suppression pattern itself.

---

## Category 6 — Style Preference

**Name**: `style-preference`

**Description**: The finding reflects a style preference not defined in CLAUDE.md, project standards, or the active linter config. The auditor may prefer one style but the project has no documented preference.

**How to detect**:
- Is this style preference documented anywhere in the project (CLAUDE.md, .eslintrc, style guide)?
- Is this a universally agreed standard (like `set -euo pipefail` for bash) or purely subjective?
- Would two senior engineers reasonably disagree on which approach is better?

**Example**: Auditing a JavaScript file. Auditor flags that the developer uses `function` declarations instead of arrow functions `() =>`. The project has no documented preference. Both are valid JavaScript. → Style preference, suppress.

**When to still report**: If the project has an explicit style guide that is violated (e.g., CLAUDE.md says "always use arrow functions in TypeScript"), this is no longer a style preference — it is a D5 Consistency finding.

---

## Quick Decision Tree

```
Finding identified →
  1. Was this present BEFORE this session? → [pre-existing] — suppress or tag
  2. Will CI/linter catch this automatically? → [linter-handled] — suppress
  3. Is there a documented justification for this pattern? → [intentional] — suppress or verify
  4. Would a senior engineer not raise this in a PR? → [pedantic-nitpick] — suppress
  5. Is there an explicit ignore directive on the line? → [lint-ignore-commented] — suppress
  6. Is this a style preference not in project standards? → [style-preference] — suppress
  7. None of the above → REPORT as finding
```

## Reporting Suppressed Findings

Suppressed findings are NOT lost — they are logged in audit metadata:

```json
{
  "suppressed_findings": [
    {
      "category": "pre-existing",
      "file": "/path/to/file",
      "line": 42,
      "summary": "Missing input validation in handleMessage()",
      "reason": "Function not modified in this audit scope — predates session"
    }
  ],
  "suppressed_count": 1
}
```

The executive summary reports: `X findings reported, Y suppressed (Z% false-positive filter efficiency)`.
