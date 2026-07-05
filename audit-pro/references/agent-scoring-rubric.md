---
name: agent-scoring-rubric
description: Standard scoring rubric for all AUDIT-PRO agents — maps findings to NPLF 4.0 scale and verdict thresholds
type: reference
created: 2026-03-21
---

# Agent Scoring Rubric

All AUDIT-PRO agents use this rubric to compute the final X/4.0 score and verdict.

## Findings → Score Mapping

| Findings Profile | Max Score | Verdict |
|-----------------|-----------|---------|
| 0 CRITICAL, 0 HIGH, ≤2 MEDIUM | 4.0 | PASS |
| 0 CRITICAL, 0 HIGH, 3+ MEDIUM | 3.5 | PASS |
| 0 CRITICAL, 1 HIGH | 3.0 max | CONDITIONAL |
| 0 CRITICAL, 2+ HIGH | 2.5 max | CONDITIONAL |
| 1 CRITICAL | 2.5 max | CONDITIONAL |
| 2+ CRITICAL | 2.0 max | FAIL |

## NPLF Dimension Aggregation

Score = mean of all evaluated dimensions (D1-D8 for procedures, subset for other types).

Dimension values: N=1, P=2, L=3, F=4.

**Blocker rule:** Any dimension at N (1) → verdict capped at CONDITIONAL regardless of mean.

## Verdict Thresholds

| Combined Score | Verdict |
|---------------|---------|
| ≥ 3.5 AND 0 critical AND no N-level dims | **PASS** |
| 2.5–3.49 OR any blocker | **CONDITIONAL** |
| < 2.5 OR 2+ CRITICAL | **FAIL** |

## Self-Verification Gate (P15)

Before emitting final output, every agent MUST:
1. Verify each CRITICAL/HIGH finding has direct file evidence (not inferred)
2. Verify score matches findings profile (table above)
3. Verify no dimension was scored without stating evidence

## Assumption Challenge (P17)

After scoring, re-read D3 (Verifiability/Correctness) and D5 (Consistency/Adequacy):
- Am I giving credit for implied context not actually written?
- If yes → reduce by 1 level

## Confidence Calibration

| Range | Meaning |
|-------|---------|
| 90-100 | Definitively a real issue, no alternative interpretation |
| 70-89 | Likely real, unusual code path could make it safe |
| 50-69 | Suspicious, needs human review |
| <50 | Do not report (suppress) |

## PromptForge Recommendation

When the audit target is a **prompt, agent definition, or skill** and the verdict is CONDITIONAL or FAIL, include this in Recommendations:
> Run `/opt {file}` to optimize with PromptForge (PE technique selection, scoring /100, meta-prompting loop).

AUDIT-PRO identifies gaps; `/opt` fixes them. Do NOT run PromptForge inline — it is a separate tool.

## How Agents Reference This File

Each agent loads this rubric on demand:
```
Read $AUDIT_PRO_ROOT/references/agent-scoring-rubric.md for scoring rules.
```
