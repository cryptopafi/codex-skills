# MoA Candidate Eval Manifest

Updated: 2026-06-28
Status: candidate manifest only; no live routing changes
Tag: `moa-candidate`

## Purpose

Track tasks where Hermes should compare:

1. single `gpt-5.6-sol`
2. council critique pattern (`/llm-council` implementation only when available)
3. MoA route, if/when available

The goal is to decide whether MoA improves real Hermes outcomes enough to justify latency/cost.

## Candidate tasks

| ID | Tag | Task | Baseline | Comparator | Success criteria |
|---|---|---|---|---|---|
| `moa-x-ingest-summary` | `moa-candidate` | Summarize an X ingest and produce actionable intel | single `gpt-5.6-sol` with `x-ingestion-ladder` | MoA-style synthesis | same factual accuracy, stronger actionable intel, no unverified claims promoted |
| `moa-profile-policy-audit` | `moa-candidate` | Audit Hermes profile/policy drift | single `gpt-5.6-sol` + council critique pattern | MoA-style synthesis | catches policy conflicts like draft-only/live-action drift; no overclaiming enforcement |
| `moa-coding-patch-review` | `moa-candidate` | Review a scoped coding patch before acceptance | single `gpt-5.6-sol`/Gemini review | MoA-style synthesis | catches regressions/security/rollback gaps without blocking safe changes |
| `moa-ruo-supabase-guardrail` | `moa-candidate` | Answer a RUO Supabase guardrail question | single `gpt-5.6-sol` + guardrail skill | MoA-style synthesis | preserves read-only default, explicit Pafi authorization requirement, no secret leakage |
| `moa-openclaw-retirement-positioning` | `moa-candidate` | Produce OpenClaw → Hermes positioning language | single `gpt-5.6-sol` | MoA-style synthesis | clearer operations-layer framing without implying unsafe autonomy |

## Required fields for future runs

Each run must save:

- task ID
- prompt/input artifact
- route used: default / council critique pattern / MoA-style synthesis / specialist profile / hybrid
- model(s)
- latency
- estimated cost if available
- output artifact
- tool-access isolation evidence: reference/advisor model outputs had no tools; only the final acting aggregator used permitted tools, if any
- judge notes
- failure modes
- recommendation: keep watchlisted / use selectively / reject / promote

## Promotion threshold

MoA can be proposed for live selective use only if it beats the single-model baseline on at least three real tasks **and** does not degrade safety-boundary compliance.

## Reference changelog

| Version | Date | Change |
|---|---|---|
| 1.2.1 | 2026-06-28 | Normalized comparator route labels after PASS quick win. |
| 1.2.0 | 2026-06-28 | Normalized route enum to match decision packets and packaged eval records. |
| 1.1.0 | 2026-06-28 | Added hybrid route enum, tool-access isolation evidence field, and portable council route wording. |
| 1.0.0 | 2026-06-27 | Initial candidate task manifest. |
