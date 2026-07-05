# DSE Registry — Domain-Specific Extensions

**Source**: FORGE-AUDIT v1.7 (DSE-WORKFLOW, DSE-RESEARCH) + Audit Pro Plan (DSE-COMPAT) + Lobster Pattern Integration 2026-03-28 (DSE-LOBSTER-001)
**Purpose**: Master list of all DSE extensions available to the Audit Pro system. Each profile declares which DSEs to activate. Multiple DSEs per audit are permitted — they split the 50% DSE weight equally.

**Scoring formula with DSEs**:
- No DSE: `combined = NPLF_core`
- 1 DSE: `(NPLF_core × 0.6) + (DSE_normalized × 0.4)`
- 2+ DSEs: `(NPLF_core × 0.5) + (sum(DSE_normalized) × 0.5 / N_DSEs)`
- DSE normalization: `dse_normalized = dse_raw × 4 / 5` (converts 1-5 scale to /4.0)
- Any DSE score < 2.5/5 (normalized < 2.0/4) → add `[DSE-WARNING]` to verdict

---

## DSE-WORKFLOW (W1-W4) — DEFINED

**Status**: ACTIVE — defined in FORGE-AUDIT v1.7 §2c
**Trigger**: Subject is a multi-agent workflow, handoff protocol, pipeline multi-step, or daemon+queue system.
**Profiles that activate this**: `nexusos.local.md`
**Dimensions**: W1-W4 (scale 1-5 each)

| Dim | Name | What to evaluate | Score guide |
|-----|------|-----------------|-------------|
| W1 | Handoff Quality | Handoff protocols between components are complete? Input/output format clear? | 5=each handoff documented with format, validation, error path. 3=functional but undocumented. 1=implicit or missing |
| W2 | State Management | System state is persistent, recoverable, and observable? | 5=state files clear, status tracking, history, rollback. 3=state present but no history/rollback. 1=state lost on restart |
| W3 | Error Recovery | What happens when a component fails? Retry, fallback, alerting? | 5=retry+fallback+alerting+degradation path per component. 3=basic error handling, manual recovery. 1=silent fail or crash |
| W4 | Idempotency | Operations are safe to re-execute? Double-run produces no side effects? | 5=all operations idempotent + documented. 3=majority idempotent, edge cases possible. 1=re-run produces duplicate/corruption |

**Quick checklist**:
- [ ] W1: Each handoff has documented format + input validation + invalid input handling
- [ ] W2: State files identified. Persistent? Can be inspected manually? Has history?
- [ ] W3: Per component: what happens on timeout/crash? Who detects? Who recovers?
- [ ] W4: Run same task twice — identical output? Zero side effects? Lock files?

**Scoring**: DSE-WORKFLOW score = arithmetic mean of W1-W4 (scale 1-5).
**Verdict impact**: Any W-dimension < 2 → add `[WORKFLOW-WARNING]` to verdict.
**Report format**: Table with per-dimension score + evidence + concrete fix per failing dimension.

**Full definition**: FORGE-AUDIT v1.7 §2c

---

## DSE-RESEARCH (R1-R4) — DEFINED

**Status**: ACTIVE — defined in FORGE-AUDIT v1.7 §2b
**Trigger**: Subject is a research engine, search pipeline, data aggregator, or multi-source scraper.
**Profiles that activate this**: `research.local.md`
**Dimensions**: R1-R4 (scale 1-5 each)

| Dim | Name | What to evaluate | Score guide |
|-----|------|-----------------|-------------|
| R1 | Source Coverage | Are all relevant sources for the domain covered? Gaps? | 5=all critical sources present + fallbacks. 3=main sources ok, 1-2 gaps. 1=critical sources missing |
| R2 | Prompt Quality | Are prompts to AI sources optimized? System prompts, role definition, output format, constraints. | 5=each AI source has domain-specific system prompt + output format + constraints. 3=prompts present but generic. 1=zero system prompt or <20 words |
| R3 | Token/Resource Scaling | Do resources (max_tokens, limits, timeout) scale with request complexity (D1→D4)? | 5=explicit scaling per depth + per source type. 3=single level but reasonable. 1=fixed hardcoded regardless of depth |
| R4 | Route Optimization | Is query routing to sources optimal? Each query type routes to highest-authority source? | 5=each route has primary+fallback optimal, zero orphan query types. 3=routing functional, 1-2 sub-optimal. 1=routing incorrect or missing |

**Quick checklist**:
- [ ] R1: List all implemented sources. Identify missing sources with authority >0.7 and free API.
- [ ] R2: For each AI source (LLM endpoint): has system prompt? >50 words? Includes output format? Includes domain context?
- [ ] R3: max_tokens/timeout parameterized per depth? D4 gets more than D1?
- [ ] R4: Each query type in router has primary with authority >0.8? Fallback is different from primary?

**Scoring**: DSE-RESEARCH score = arithmetic mean of R1-R4 (scale 1-5).
**Verdict impact**: Any R-dimension < 2 → add `[RESEARCH-WARNING]` to verdict.
**Report format**: Table with per-dimension score + evidence + concrete fix per failing dimension.

**Full definition**: FORGE-AUDIT v1.7 §2b

---

## DSE-COMPAT (P1-P6) — DEFINED

**Status**: ACTIVE — defined in Audit Pro Plan (replicated-roaming-lark.md)
**Trigger**: Auto-activates when subject is a skill, plugin, agent, or procedure (any exportable artifact).
**Profiles that activate this**: `nexusos.local.md`, `openclaw.local.md`
**Dimensions**: P1-P6 (scale 1-5 each)

| Dim | Name | What to evaluate | Score guide |
|-----|------|-----------------|-------------|
| P1 | Structure Compliance | Follows standard template? (FORGE §1-§7 for procedures, plugin.json for plugins, SKILL.md frontmatter for skills, agent frontmatter for agents) | 5=all required sections present + correct format. 3=most present, 1-2 missing. 1=skeleton only |
| P2 | Path Independence | Zero hardcoded absolute paths? Uses `$AUDIT_PRO_ROOT`, `${AUDIT_BASE_DIR}`, or relative refs? | 5=all paths parameterized. 3=most ok, 1-2 hardcoded. 1=hardcoded $HOME or absolute paths throughout |
| P3 | Model Independence | Runs on different model without modification? No model-specific tool names or features? | 5=fully model-agnostic. 3=minor adaptations needed. 1=deeply coupled to one model's tool API |
| P4 | Dependency Declaration | All dependencies explicitly listed in prerequisites/§5? (packages, scripts, env vars, APIs) | 5=all declared + version pinned. 3=most declared, 1-2 implicit. 1=undocumented dependencies |
| P5 | Interface Clarity | Input/output documented, parsable, unambiguous? JSON schema if structured? | 5=full schema + examples. 3=documented but informal. 1=undocumented or ambiguous |
| P6 | Self-Contained | Can run without external undocumented context? All referenced files exist or noted as optional? | 5=fully standalone. 3=1-2 external refs undocumented. 1=depends on context only author knows |

**Scoring**: DSE-COMPAT score = arithmetic mean of P1-P6 (scale 1-5).
**Verdict impact**: Any P-dimension < 2 → add `[PORTABILITY-WARNING]` to verdict.
**Report format**: Table with per-dimension score + evidence + concrete fix per failing dimension.

---

## DSE-LOBSTER-001 (G1-G4) — DEFINED

**Status**: ACTIVE — defined 2026-03-28 (Lobster Pattern Integration)
**Trigger**: Subject is a standardized V2 agent, skill with side effects (cost/deploy/restart/external write), multi-step pipeline (>3 sequential steps), or any artifact that does inter-agent I/O.
**Profiles that activate this**: `nexusos.local.md`
**Dimensions**: G1-G4 (scale 1-5 each)

| Dim | Name | What to evaluate | Score guide |
|-----|------|-----------------|-------------|
| G1 | Gate Coverage | Are all risky/irreversible actions protected by `approval-gate.sh`? Risky = cost >$5, external deploy, restart live PID, bulk send, publish. | 5=all risky actions gated + documented in iron-laws.md. 3=most gated, 1-2 ungated but low risk. 1=risky actions with no gate, or gates present but bypassable by LLM |
| G2 | Checkpoint Coverage | Do multi-step pipelines (>3 sequential steps) use `checkpoint.sh` for resume-after-crash? Pipelines with <=3 steps may skip with documented justification. | 5=every sequential step checkpointed + resume tested. 3=checkpointing present but incomplete (some steps skipped). 1=no checkpointing in multi-step pipeline, or pipeline not resumable |
| G3 | Contract Coverage | Are inter-agent I/O boundaries validated with typed contracts (`validate-contract.sh` or equivalent schema)? | 5=all inputs validated on entry + all outputs validated on exit + contracts in contracts.md. 3=contracts exist but validation not enforced at runtime. 1=no typed contracts, agents exchange unvalidated JSON/text |
| G4 | Iron Law Documentation | Are Lobster decisions (which actions gated, which skipped and why) documented in the agent's iron-laws.md? | 5=dedicated IL-N section with gated actions list + skip justifications. 3=mentioned but not structured as iron law. 1=no documentation of Lobster decisions |

**Quick checklist**:
- [ ] G1: List all actions with side effects. Each one either has a gate OR a documented skip reason.
- [ ] G2: Count sequential steps. >3 = checkpoint.sh wired. <=3 = documented skip.
- [ ] G3: Grep for `validate-contract.sh` or schema validation at agent boundaries. Present?
- [ ] G4: iron-laws.md has IL-N "Structural Gates (Lobster Pattern)" section?

**Scoring**: DSE-LOBSTER score = arithmetic mean of G1-G4 (scale 1-5).
**Verdict impact**: Any G-dimension < 2 → add `[LOBSTER-WARNING]` to verdict.
**Report format**: Table with per-dimension score + evidence (which actions gated/ungated, which steps checkpointed/not, which contracts validated/missing).

**Relationship to DSE-WORKFLOW**: DSE-WORKFLOW evaluates workflow quality (handoffs, state, recovery, idempotency). DSE-LOBSTER evaluates structural safety enforcement (gates, checkpoints, contracts, documentation). They are complementary: a workflow can score high on W1-W4 but fail G1-G4 if safety is achieved through LLM behavior rather than filesystem gates.

**Reference scripts**: standardized skill-local approval/checkpoint/contract scripts when present.

---

## DSE-SEO-001 — TODO

**Status**: TODO — define at profile build time (Audit Pro Plan Step 8)
**Trigger**: Subject is an SEO strategy, content plan, keyword research document, or technical SEO configuration.
**Profiles that declare this**: `seo.local.md`
**Dimensions**: Not yet defined.

**Interim behavior**: Until DSE-SEO-001 dimensions are formally defined, the `seo.local.md` profile uses default NPLF scoring (D1-D8) with SEO-specific `critical_patterns` for finding detection. No DSE scoring penalty applies.

**Build instructions**: When building DSE-SEO-001, define 3-6 dimensions on scale 1-5, each addressing an SEO-specific quality axis not covered by NPLF (e.g., keyword intent alignment, technical crawlability score, E-E-A-T signal completeness, internal link architecture quality). Add to this registry and update `seo.local.md`.

---

## DSE-COMPLIANCE-001 — TODO

**Status**: TODO — define at profile build time (Audit Pro Plan Step 8)
**Trigger**: Subject involves regulatory compliance, legal requirements, KYC/AML, GDPR, licensing.
**Profiles that declare this**: `compliance.local.md`
**Dimensions**: Not yet defined.

**Interim behavior**: Until DSE-COMPLIANCE-001 dimensions are formally defined, the `compliance.local.md` profile uses default NPLF scoring (D1-D8) with compliance-specific `critical_patterns`. No DSE scoring penalty applies.

**Build instructions**: When building DSE-COMPLIANCE-001, define 4-6 dimensions covering regulatory completeness (are all required controls present?), jurisdiction accuracy (are regulations cited for the correct jurisdiction and current version?), audit trail quality (is there sufficient logging for regulatory review?), consent mechanism completeness (for GDPR/privacy), and sanctions/KYC coverage depth.

---

## DSE-CODE-001 — TODO

**Status**: TODO — define at profile build time (Audit Pro Plan Step 8)
**Trigger**: Subject is executable code (JS, TS, Python, Bash, or other programming language).
**Profiles that declare this**: `code.local.md`
**Dimensions**: Not yet defined.

**Interim behavior**: Until DSE-CODE-001 dimensions are formally defined, the `code.local.md` profile uses default NPLF scoring (D1-D8) with code-specific `critical_patterns`. No DSE scoring penalty applies.

**Build instructions**: When building DSE-CODE-001, define 4-6 dimensions covering security posture (OWASP Top 10 coverage), testability (test coverage and test quality), error handling completeness (no swallowed errors, all paths covered), performance characteristics (no obvious N+1 queries, unbounded loops, memory leaks), and platform compatibility (bash 3.2 for shell scripts, Node version compatibility for JS/TS).

---

## DSE-FINANCIAL-001 — TODO

**Status**: TODO — define at profile build time (Audit Pro Plan Step 8)
**Trigger**: Subject involves financial models, trading strategies, revenue projections, or monetary calculations.
**Profiles that declare this**: `financial.local.md`
**Dimensions**: Not yet defined.

**Interim behavior**: Until DSE-FINANCIAL-001 dimensions are formally defined, the `financial.local.md` profile uses default NPLF scoring (D1-D8) with financial-specific `critical_patterns`. No DSE scoring penalty applies.

**Build instructions**: When building DSE-FINANCIAL-001, define 4-5 dimensions covering: reconciliation completeness (can all outputs be traced back to inputs?), methodology transparency (are assumptions and formulas explicit?), bias detection (survivorship bias, look-ahead bias, data snooping), confidence quantification (are point estimates accompanied by ranges and sensitivity analysis?), and source independence (are the 3 reconciliation sources genuinely independent?).

---

## DSE-SPEC-001 — TODO

**Status**: TODO — define at profile build time (Audit Pro Plan Step 8)
**Trigger**: Subject is suspected to have drifted from specification, from current infrastructure, or from other active documents.
**Profiles that declare this**: `spec-drift.local.md`
**Dimensions**: Not yet defined.

**Interim behavior**: Until DSE-SPEC-001 dimensions are formally defined, the `spec-drift.local.md` profile uses default NPLF scoring (D1-D8) with drift-specific `critical_patterns`. No DSE scoring penalty applies.

**Build instructions**: When building DSE-SPEC-001, define 3-5 dimensions covering: reference freshness (what percentage of external references resolve correctly?), spec-to-reality delta (how many behaviors described differ from what the code/config actually does?), cross-document consistency (how many other active documents reference this one with consistent claims?), temporal drift score (age since last update × count of external dependencies changed since update), and deprecation risk (is this superseded by a newer document or system?).

---

## Adding New DSEs

**Naming conventions**:
- Dimension prefix: single letter matching the DSE's domain (W=Workflow, R=Research, P=Portability/Compat, G=Governance/Gates). Choose a unique letter not already taken.
- DSE ID suffix: `-001` indicates versioned DSEs that may evolve (e.g., DSE-LOBSTER-001 may get -002). Bare names (DSE-WORKFLOW) are stable/foundational. Use `-NNN` suffix for domain-specific extensions added after the initial set.

To add a new DSE:
1. Define trigger condition (what subject type activates it?)
2. Choose a unique dimension prefix letter (check existing: W, R, P, G)
3. Define 3-6 dimensions on scale 1-5 with explicit 1/3/5 calibration in score guide
4. Write a quick checklist (4 binary items)
5. Add "Scoring", "Verdict impact", and "Report format" subsections (match DSE-COMPAT format)
6. Add to this registry
7. Create or update the profile(s) that activate it
8. Update `AUDIT-PRO.md §7 DSE Registry` reference
