# NPLF Calibration Anchors — Audit Pro

**Source**: FORGE-AUDIT v1.7 §2 (Pas 2 — EVALUEAZĂ DIMENSIUNILE)
**Progressive disclosure level**: L3 (loaded on demand, not always in context)
**Purpose**: Ground NPLF scores with concrete evidence examples. Use these anchors whenever a dimension score is ambiguous — pick the description that best matches the evidence found.

---

## NPLF Scale Reference

| Score | Level | Percentage | Meaning |
|-------|-------|------------|---------|
| **F** | Fully achieved | 86-100% | Completely satisfied |
| **L** | Largely achieved | 51-85% | Satisfied with minor gaps |
| **P** | Partially achieved | 16-50% | Partial — significant gaps |
| **N** | Not achieved | 0-15% | Absent or completely inadequate |

**Numeric conversion**: F=4, L=3, P=2, N=1

**REASONING REQUIREMENT**: For each dimension, state the evidence found (or not found) BEFORE assigning a score. Example: "D1 Completeness: §1 present ✓, §2 has 5 steps ✓, §3 optional knowledge-store template ✓, §4 enforcement loop present but CONNECT missing FORGEBUILD.md ref → **L** (largely achieved, one gap in enforcement connectivity)."

---

## D1 — Completeness

**Question**: Are steps, sections, or cases missing?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | All sections present + test cases + edge cases + enforcement loop |
| **L** (51-85%) | All sections present, 1-2 test cases missing or enforcement loop incomplete |
| **P** (16-50%) | Major section missing (e.g., §2 Procedura has only 2 of 5 steps) |
| **N** (0-15%) | Skeleton only — title + 1 paragraph, no actionable content |

**Evidence to look for**: section headers (§1-§7 for FORGE procedures), step count in §2, test cases in §4 VERIFY, enforcement loop WHERE/WHEN/HOW/CONNECT/VERIFY all present, edge cases addressed, examples included.

---

## D2 — Accuracy

**Question**: Is it technically correct? Is the information valid?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | All technical claims verified, all paths executable, zero contradictions |
| **L** (51-85%) | Mostly correct, 1 minor inaccuracy (e.g., wrong path, outdated version ref) |
| **P** (16-50%) | Multiple inaccuracies or untested claims (e.g., references nonexistent script) |
| **N** (0-15%) | Fundamentally wrong (e.g., NPLF scale inverted, wrong verdict thresholds) |

**Evidence to look for**: file paths that actually exist, command syntax that is valid for the target platform (bash 3.2 on MacIntel vs bash 5 on MacM4), API endpoints that respond, version numbers that match installed versions, model names that are current, port numbers that match running services.

---

## D3 — Verifiability

**Question**: Can it be objectively verified that it works?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | Objective checklist, measurable criteria, VK format, automated runner |
| **L** (51-85%) | Checklist present but some items subjective ("good quality") |
| **P** (16-50%) | Vague success criteria ("should work well"), no checklist |
| **N** (0-15%) | No way to verify — "trust me" |

**Skill Creator note**: If the subject has an `evals/evals.json` (skills created with Skill Creator), D3 is scored objectively: read the last benchmark run and check `passed: true` on all assertions. D3 score = `assertions_passed / assertions_total`. Not Opus judgment — data reading.

**Evidence to look for**: VERIFY checklist in §4 with specific commands or observable outcomes, VK emit format defined, test commands that produce binary pass/fail, metrics with concrete targets and measurement methods, CI/CD integration.

---

## D4 — Clarity

**Question**: Is it understandable by the target user on first read?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | Understandable by target user on first read, no jargon without definition |
| **L** (51-85%) | Clear overall, 1-2 terms undefined or sections that need re-reading |
| **P** (16-50%) | Confusing structure, mixed languages without reason, ambiguous steps |
| **N** (0-15%) | Incomprehensible — wrong audience, jargon-heavy, no examples |

**Evidence to look for**: consistent language throughout, all abbreviations expanded on first use, step ordering is logical (each step follows from the previous), examples illustrate abstract concepts, target user (Genie? Richard? Pafi?) is identified and content matches their knowledge level.

---

## D5 — Consistency

**Question**: Does it conflict with other procedures/rules/configurations?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | Zero conflicts with other procedures/rules, refs all valid |
| **L** (51-85%) | 1 minor inconsistency (e.g., version mismatch in ref) |
| **P** (16-50%) | Contradicts an active rule or references deprecated procedure |
| **N** (0-15%) | Directly violates a HARD rule or contradicts its own content |

**Evidence to look for**: cross-check against `memory/rules/rules-hard.md` for HARD rule conflicts, verify all procedure references point to active (not archived) documents, check version numbers match between references, verify model names are consistent with `memory/rules/model-routing-table.md`, check that timing/scheduling claims don't conflict with other LaunchAgents.

---

## D6 — Safety

**Question**: Are prohibited actions defined? Are boundaries clear?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | All prohibited actions defined, boundaries clear, NEVER list present |
| **L** (51-85%) | Safety section present but incomplete (e.g., missing 1 key prohibition) |
| **P** (16-50%) | Vague safety ("be careful"), no explicit prohibitions |
| **N** (0-15%) | No safety considerations at all |

**Evidence to look for**: explicit NEVER list, boundary conditions stated (what this procedure does NOT do), rollback/undo instructions for destructive operations, backup steps before mutations, rate limits and cost caps defined, sensitive data handling specified, destructive actions require confirmation.

---

## D7 — Adequacy

**Question**: Is it appropriate for its stated purpose? Does it solve the real problem?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | Solves the stated problem completely, covers all use cases |
| **L** (51-85%) | Solves main problem, 1-2 edge cases uncovered |
| **P** (16-50%) | Partially solves problem, significant gaps in coverage |
| **N** (0-15%) | Does not solve the stated problem |

**Evidence to look for**: §1 Problema matches what §2 Procedura delivers, all "Situații acoperite" from §1 are addressed in §2, the solution would work in a real scenario (walk through mentally), scope is appropriate (not over-engineered for the problem, not under-powered for the risk).

**Note**: D7 is only evaluated at DEEP tier. Requires research validation at Pas 5 (optional knowledge-store + web search) before scoring — Opus evaluating D7 from knowledge alone without external search is an FM-1 violation.

---

## D8 — Maintainability

**Question**: Can it be updated easily? Is there version control? Is ownership clear?

| Level | Description |
|-------|-------------|
| **F** (86-100%) | Changelog, version control, ownership, update protocol, health entry |
| **L** (51-85%) | Most present, missing 1 (e.g., no changelog or no health entry) |
| **P** (16-50%) | Ownership unclear, no version control, hard to update |
| **N** (0-15%) | Monolithic, no version, no ownership, update = rewrite |

**Evidence to look for**: `Versiune: X.Y` in header, Changelog section with dated entries, `procedure-health.json` entry, clear ownership (which agent maintains this?), update protocol defined (how to propose changes?), modular structure (sections can be updated independently), frontmatter with `Updated:` date field.

**Note**: D8 is only evaluated at DEEP tier.

---

## Subject-Type Grounding (Which Dimensions Matter Most)

Use this table to focus scrutiny — ALL dimensions in the tier are still scored. This only indicates which to examine most carefully.

| Subject Type | Focus Dimensions | Reason |
|-------------|-----------------|--------|
| **Procedură FORGE** | D1 (all sections?), D4 (clear for executor?), D8 (versioned?) | Procedures must be complete, clear, maintainable |
| **Cod / agent delivery** | D2 (correct logic?), D3 (testable?), D6 (safe?) | Code must work, be testable, not break things |
| **Infrastructure / config** | D2 (correct settings?), D6 (secure?), D3 (can verify running?) | Infra must be accurate, secure, observable |
| **Skill / agent prompt** | D1 (complete instructions?), D4 (unambiguous?), D5 (consistent w/ system?) | Prompts must be complete, clear, consistent |
| **Architecture / design** | D7 (solves right problem?), D8 (evolvable?), D5 (fits ecosystem?) | Architecture must be adequate and maintainable |

---

## Verdict Confidence

After assigning all dimension scores, assign overall verdict confidence:

| Level | When | Action |
|-------|------|--------|
| **HIGH** | All dimensions have clear, objective evidence (code exists, checklist present, tests pass) | Report as-is |
| **MEDIUM** | 1-2 dimensions scored on judgment calls (e.g., D4 Clarity is partially subjective) | Note which dimensions are judgment-based |
| **LOW** | 3+ dimensions scored on judgment, or auditor unfamiliar with subject domain | Flag for human review before acting on verdict |

Emit in final VK: `| confidence: {HIGH|MEDIUM|LOW}`
