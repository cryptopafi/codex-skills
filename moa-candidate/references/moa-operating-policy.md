# Hermes MoA Operating Policy

Updated: 2026-06-28
Source: YanXbt X ingest on Hermes Agent Mixture of Agents (MoA)
Source URL: https://x.com/IBuzovskyi/status/2070619684257530162
Status: local operating guidance; **not** live routing policy

## Bundled source snapshot

Ingest date: 2026-06-27
Source type: external X post; not independently verified in local evals
Claim summary: the post described a Hermes Agent MoA setup and reported quality uplifts versus named single-model baselines.
Reported benchmark values: contextual non-evidence only; do not use the public percentages as benchmark results unless reproduced locally.
Evidence status: no archive/hash is used as evidence in this bundle; the public percentages remain non-evidence until reproduced locally.
Policy status: treat as unverified market/product intel only.

## Decision

MoA is a candidate **answer-quality layer**, not a replacement for Hermes profiles, a council critique pattern, or routing/approval policy.

Use MoA only when the cost of a mediocre answer is high enough to justify extra latency and token spend.

## 1. High-value-task-only rule

MoA may be tested or used for:

- architecture reviews
- routing-policy changes
- profile/SOUL/skill edits
- sensitive final report QA
- strategy decisions
- coding patch review where hallucinated confidence is expensive
- source-ingest synthesis when conflicting evidence exists
- RUO/Supabase guardrail reasoning where a wrong answer can mutate operational data

MoA should **not** be default for:

- casual chat
- simple summaries
- single-source lookups
- routine file reads
- low-risk command execution
- already-deterministic checks

## 2. MoA vs council critique vs profiles

| Layer | Job | Use when | Do not use for |
|---|---|---|---|
| MoA | Same prompt → multiple model answers → aggregator synthesis | Need stronger final answer quality from parallel model diversity | Disagreement discovery, task ownership, policy enforcement |
| council critique pattern | Five lenses -> peer review -> chairman verdict; `/llm-council` is one implementation when available | Stakes are high and disagreement/blind spots matter | Routine synthesis or low-risk speed-sensitive tasks |
| Hermes profiles | Business-function ownership + tools + safety envelope + evidence | Work needs execution, boundaries, recurring responsibility, or specialist tools | Merely improving one answer |

## 3. Guardrail: benchmark claims are not policy

The YanXbt post at the source URL above reports MoA benchmark percentages, but those values are contextual non-evidence for Hermes. Treat them as unverified market/product intel until reproduced locally.

Do **not** change default routing, model ranking, or approval policy based only on those percentages.

Promotion rule:

1. define local eval tasks
2. run single-model baseline
3. run a council critique baseline where relevant (`/llm-council` only when available)
4. run MoA candidate route if available
5. compare quality, latency, cost, and failure mode
6. only then propose routing-policy changes

## 4. Evaluation questions

For each MoA candidate task, record:

- Did MoA improve correctness, not just verbosity?
- Did it catch a blind spot single-model missed?
- Did it preserve Hermes safety/approval boundaries?
- Was the latency/token cost justified?
- Did the aggregator suppress useful dissent?
- Would a council critique pattern have been better because disagreement mattered?

## Reference changelog

| Version | Date | Change |
|---|---|---|
| 1.1.0 | 2026-06-28 | Marked public benchmark percentages as contextual non-evidence unless locally reproduced; portable council route language. |
| 1.0.0 | 2026-06-27 | Initial operating policy from Hermes MoA ingest. |

## 5. Current status

MoA is **watchlisted / eval-candidate only**.

No live routing change has been made.
