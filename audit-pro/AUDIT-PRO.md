# AUDIT-PRO v1.3 — Procedură Standard de Operare

**Status**: ACTIVE
**Created**: 2026-03-20
**Last Updated**: 2026-05-22
**Version**: 1.3
**Rule**: QUAL-H-004 (Verify-Before-Assert)
**Scope**: Universal audit plugin — 9 audit types, 10 specialized agents, hybrid NPLF scoring, Ralph loop convergence, cross-model dispatch, dual-compat (Claude Code + external runtime).
**Parent**: FORGE-AUDIT v1.7
**Research basis**: ISO 19011:2018, ISO 15504 SPICE, CMMI v2.0, Anthropic Plugin Dev patterns, Skill Creator eval methodology, PR Review Toolkit confidence scoring, Hookify rule-as-data, Ralph Loop convergence.

---

## §1 Problema

### De ce e nevoie de un audit unificat

FORGE-AUDIT v1.7 este battle-tested și stabil, dar are limitări structurale care devin vizibile la scară:

1. **Single-model only** — Nu există mecanism nativ de dispatch cross-model (Claude CLI Opus 4.8 / Gemini). Orice audit extern e ad-hoc, fără protocol standardizat de merge al findings-urilor sau de deduplicare.
2. **Fără loop de convergență** — FORGE-AUDIT produce un raport punct-în-timp. Nu există Ralph loop care să aplice automat fix-uri și să re-auditeze până la PASS sau platou.
3. **Fără confidence filtering** — Orice finding produs de auditor apare în raport, inclusiv cele cu incertitudine ridicată sau cele care sunt false positives cunoscute. Nu există scoring 0-100 per finding.
4. **Fără domain profiles** — Același template se aplică unui config .env și unui sistem multi-agent distribuit. Nu există profil care să amplifice dimensiunile relevante per domeniu.
5. **Fără portability audit** — Nu există mecanism standardizat de a verifica dacă un artifact (skill, plugin, agent, procedură) e portabil și auto-conținut. DSE-COMPAT (P1-P6) nu era definit.
6. **Proceduri și skill-uri de audit fragmentate** — existau mai multe fluxuri de audit separate, fără interfață comună, fără optional knowledge-store logging unificat, fără output format consistent.
7. **Fără agenți specializați** — Un singur auditor generalist ratează categorii întregi de probleme: silent failures, prompt injection, portabilitate, drift procedural.

AUDIT-PRO rezolvă toate aceste probleme printr-un singur workflow modular: skill router + roluri specializate inline + profiles + optional hooks + Ralph loop + cross-model seeding. În instalarea portabilă Hermes, rolurile de auditor sunt definite în această procedură și în `references/`; nu există un director `agents/` separat obligatoriu.

---

## §2 Procedura — 12-Step Flow

### Step 1: RESOLVE TARGET

Identifică și normalizează ținta auditului înainte de orice altă acțiune.

**Target types acceptate:**

| Input | Rezoluție |
|-------|-----------|
| `/absolute/path/to/file.md` | Direct — citește fișierul, calculează linii |
| `/absolute/path/to/dir/` | Glob recursiv `**/*` — exclude `.git/`, `node_modules/`, `*.local.md` |
| `m4-NNN` | Caută în `${AUDIT_WORKSPACE_DIR:-$AUDIT_PRO_ROOT/state/sessions/}` → găsește output files list |
| descriere text | Caută în `${AUDIT_SKILLS_DIR:-$AUDIT_PRO_ROOT/../}` + current workspace cu Glob — primul match relevant |
| `last` / `latest` | Citește `${AUDIT_PRO_ROOT:-$HOME/.hermes/skills/audit-pro}/state/audit-pro-loop.local.md` `target_path` field |

**Configurable paths (env vars):**
- `AUDIT_WORKSPACE_DIR` — default `$AUDIT_PRO_ROOT/state/sessions/`
- `AUDIT_SKILLS_DIR` — default `$AUDIT_PRO_ROOT/../`

Set these env vars to override defaults for non-standard installations.

**Output Step 1:**
- Lista completă de fișiere (paths absolute)
- Total linii (sumă)
- Subject type detection: `code` | `procedure` | `skill` | `plugin` | `architecture` | `config` | `prompt`

**Subject type detection logic:**
- `.sh` / `.py` / `.ts` / `.js` + cod executabil → `code`
- `.md` cu §1-§4 → `procedure`
- `SKILL.md` în target sau în cel mai apropiat ancestor din `${AUDIT_SKILLS_DIR:-$AUDIT_PRO_ROOT/../}` → `skill` (parent-dir location is only a secondary hint; never classify as skill without SKILL.md evidence)
- `plugin.json` sau `.claude-plugin/` → `plugin`
- Multiple fișiere de arhitectură + design docs → `architecture`
- `.env` / `.plist` / `.json` config / `.yaml` non-procedural → `config`
- System prompt / SOUL.md / agent personality → `prompt`

Emit VK: `🔍 [AUDIT-PRO] target: {N files, M lines} | type: {subject_type}`

---

### Step 2: LOAD PROFILE

Profilul controlează toate pragurile, extensiile și comportamentul auditului.

**Prioritate:**
1. Flag explicit `--profile X` → caută `profiles/X.local.md`
2. Fără flag → `profiles/default.local.md`
3. Fișier lipsă → eroare, listează profilele disponibile

**Câmpuri YAML obligatorii în orice profil:**

```yaml
---
name: {profile-name}
dimensions_emphasis: [D1, D2, ...]          # dimensiuni NPLF de scrutinizat mai atent
dse_extensions: [DSE-WORKFLOW, DSE-COMPAT]  # DSE-uri de activat automat
confidence_threshold: 70                    # findings sub prag → suprimate
auto_loop: true                             # Ralph auto-loop pe non-code
max_iterations: 3                           # max iterații Ralph loop
critical_patterns: ["pattern1", "pattern2"] # regex pentru findings CRITICAL auto
best_practices_source: "references/"
compatibility_targets: ["hermes", "portable-skill"]
false_positive_categories: ["pre-existing", "linter-handled", "intentional"]
per_dimension_blockers: {D6: "N"}           # D la N → verdict max CONDITIONAL
fix_deadlines: {critical: 7, high: 14, medium: 30}
---
```

Emit VK: `🔍 [AUDIT-PRO] profile: {name} | dse: {list} | threshold: {N}`

---

### Step 3: CLASSIFY TIER + DSE

**Tier selection:**

| Tier | Când | Dimensiuni | Timp estimat |
|------|------|-----------|-------------|
| **LIGHT** | <50 linii, config change, fix minor | D1-D3 plus any explicit per-dimension blockers from the active profile (for default profile, D6 safety blocker is still checked) | ~3 min |
| **STANDARD** | Feature nouă, delivery agent, integrare | D1-D6 | ~15 min (DEFAULT) |
| **DEEP** | Arhitectură, securitate, producție | D1-D8 | ~30 min |

**Auto-escalation:** LIGHT escalates to STANDARD on any D1-D3 = N OR any active per-dimension blocker at N (example: default profile checks D6 safety even in LIGHT; D6=N caps verdict and escalates).

**DSE auto-detect** (verifică TOATE în ordine — multiple DSE-uri permise):

| DSE | Trigger |
|-----|---------|
| DSE-WORKFLOW | Pipeline multi-step, multi-agent handoff, daemon+queue, state management |
| DSE-RESEARCH | Research engine, search pipeline, agregator de date, scraper multi-sursă |
| DSE-COMPAT | Orice artifact exportabil: skill, plugin, agent, procedură (AUTO pe aceste tipuri) |

**Regula CHECKLIST (FM-5 prevention):** După detectarea primului DSE, auditorul TREBUIE să verifice explicit fiecare DSE rămas: "Subiectul califică și pentru DSE-X?" Fără acest check = violation.

**Precedență DSE:** auto-detectarea DSE este obligatorie și aditivă. `profiles/*.local.md` poate adăuga DSE-uri explicite prin `dse_extensions`, dar o listă goală NU dezactivează DSE-urile auto-detectate (ex: DSE-COMPAT pe skill/plugin/agent/procedură).

Emit VK: `🔍 [AUDIT-PRO] tier: {TIER} | dse: {DSE-NAME(s)|none}`

---

### Step 4: ROUTE — Agent Selection + Model Selection

**Subject type → agent mapping:**

| Subject Type | Primary Agent | Secondary Agents | Model |
|-------------|--------------|-----------------|-------|
| `code` | `code-auditor` | `silent-failure-auditor`, `bestpractices-auditor` | Codex/GPT-5.6 Sol (`max`) |
| `procedure` | `procedure-auditor` | `bestpractices-auditor` | Codex/GPT-5.6 Sol (`max`) |
| `skill` | `skill-auditor` | `procedure-auditor` (structure), `bestpractices-auditor` | Codex/GPT-5.6 Sol (`max`) |
| `plugin` | `plugin-auditor` | `skill-auditor` (if has SKILL.md) | Codex/GPT-5.6 Sol (`max`) |
| `architecture` | `architecture-auditor` | `config-auditor`, `bestpractices-auditor` | Codex/GPT-5.6 Sol (`max`) |
| best-practices check | `bestpractices-auditor` | — | Codex/GPT-5.6 Sol (`max`) |
| `config` | `config-auditor` | `silent-failure-auditor` | Codex/GPT-5.6 Sol (`max`) |
| `prompt` | `prompt-auditor` | — | Codex/GPT-5.6 Sol (`max`) |
| portability explicit | `plugin-auditor` (DSE-COMPAT) | any primary agent | Codex/GPT-5.6 Sol (`max`) |
| confidence scoring | `confidence-scorer` | — | Codex/GPT-5.6 Sol (`max`) internal confidence pass |

Canonical role term: **in-session reconciler** = the active agent/session/agent-runtime auditor that reads external findings, audits independently, and owns final findings/verdict. Older wording (`agent`, `agent/session`, `agent runtime`) refers to this same role unless explicitly marked external.

Per-agent rubrics: `references/agent-scoring-rubric.md`.

`confidence-scorer` is an internal Codex/GPT-5.6 Sol (`max`) scoring pass. It filters or downgrades low-confidence findings and does not create new findings unless the main audit pass independently verifies them.

**Model selection:**

| Condiție | Mode | Modele |
|---------|------|--------|
| <300 linii + fără bash + fără security | `single` | Codex/GPT-5.6 Sol (`max`) authority |
| ≥300 linii SAU bash SAU security | `crossmodel` | Claude CLI discovery + Gemini discovery + Codex/GPT-5.6 Sol (`max`) reconciliation |
| Plans / architecture docs | `crossmodel` | Claude CLI discovery + Gemini discovery + Codex/GPT-5.6 Sol (`max`) reconciliation |
| `--codex-only` / `--crossmodel` forced | override | Forțează Codex single-authority sau three-lane cross-model |

Emit VK: `🔍 [AUDIT-PRO] mode: {single|crossmodel} | agents: {list}`

---

### Step 5: PRE-FLIGHT

Verifică disponibilitatea modelelor înainte de dispatch. Codex CLI (`codex --version`) este obligatoriu pentru audit normal și pentru reconcilierea finală. Claude CLI (`claude --version`) și Gemini CLI (`gemini --version`) sunt obligatorii numai pentru `--crossmodel`; dacă unul lipsește sau eșuează, cross-model audit trebuie să producă raport `.failed.md`, nu să se degradeze silențios la single-model.

**Decision matrix:**

| Claude CLI Opus 4.8 | Gemini | agent/session | Sonnet | Acțiune |
|---------|--------|------|--------|---------|
| ✅ | ✅ | ✅ | ✅ | Full 3-auditor triangle, proceed |
| ❌ | ✅ | ✅ | ✅ | 2-auditor: agent/session + Gemini |
| ✅ | ❌ | ✅ | ✅ | 2-auditor: agent/session + Claude CLI Opus 4.8 |
| ❌ | ❌ | ✅ | ✅ | Opus solo, log WARNING |
| ❌ | ❌ | ❌ | ✅ | DEGRADED — Sonnet colectează date, verdict DEFERRED (AP-001). >1h → [DEGRADED-ABORT]. Alertă Pafi. |
| ❌ | ❌ | ❌ | ❌ | ABORT — alertă Pafi, write to pending/ |

**ENFORCEMENT (HARD — no exceptions):**
- If `--light` is NOT passed AND model-availability returns FULL_TRIANGLE or 2-auditor → you **MUST** dispatch ALL available external models. Skipping an available model is a **violation**.
- If `--light` IS passed → Opus-solo is correct, skip external dispatch.
- If user explicitly passes `--mode opus` → Opus-solo is correct.
- In ALL other cases, dispatch every model that pre-flight reports as available. Log which models were dispatched in the VK.
- **NEVER** silently downgrade from cross-model to Opus-solo when external models are available. If you skip a model, you MUST log the reason (auth fail, timeout, preflight fail) — not "I chose not to".

---

### Step 6: SANITIZE

**Se aplică DOAR în cross-model mode** înainte de orice dispatch extern.

Rulează `scripts/sanitize-payload.sh` pe toate fișierele target:
- Strip regex: valori `API_KEY`, `SECRET`, `TOKEN`, `PASSWORD` (keep key names, replace values cu `[REDACTED]`)
- Replace `$HOME` și `/Users/pafi` cu `~`
- Replace toate path-urile absolute cu versiuni relative unde posibil

**Failure handling:** Dacă sanitize eșuează (exit non-zero) → abort cross-model dispatch → fallback Opus-solo → log warning în output. Nu bloca auditul pentru un sanitize eșuat — degradează modul.

#### External Model Context Header

Orice payload trimis unui model extern (Claude CLI Opus 4.8, Gemini) TREBUIE să includă un context header prepended înainte de conținutul sanitizat:

```
--- AUDIT-PRO CONTEXT ---
Directory structure of files included in this payload:
{directory tree of source files, e.g. output of `tree` or glob list}

DISCLAIMER: You received Tier 1 files only. Paths in plugin.json are relative to the plugin root. Do not flag missing files unless they are referenced within the files you received AND are not marked as optional.

Model roles in this audit system:
- Opus = authority (audit + verdict). Only Opus produces findings and verdicts.
- Sonnet = confidence scorer + fix lane (no findings, no verdicts).
- External models (you) = discovery only. Your findings require Opus confirmation before being included in the final report.

Your task: produce findings in the standard JSON schema only. Do NOT produce a verdict or score. Do NOT reference files not included in this payload.
--- END CONTEXT ---
```

Adaugă header-ul ÎNAINTE de primul fișier în payload. Nu sanitiza header-ul în sine.

---

### Step 7: EXECUTE

Lansează agenții selectați. Agenții independenți rulează în paralel; agenții dependenți secvențial.

**Fiecare agent:**
1. Citește toate fișierele target
2. Aplică rubrica sa specifică (definită inline în tabelele de routing, `references/`, și secțiunile DSE din această procedură; instalarea portabilă Hermes nu necesită director `agents/`)
3. Produce findings în schema standard (vezi §Finding Item Schema)
4. Returnează lista de findings + dimensiunile NPLF evaluate

**Agent-level error recovery:**
1. Retry o dată cu exponential backoff (1s → 2s)
2. Retry eșuat → dimensiunile agentului marcate `SKIPPED` cu motiv în raport
3. Continuă cu agenții rămași — nu abort tot auditul
4. Dacă ≥3 agenți SKIPPED → flag `[PARTIAL-AUDIT]` + verdict max CONDITIONAL
5. Dacă agentul SKIPPED acoperă un per-dimension blocker → flag `[BLOCKER-UNCHECKED]`

**Cross-model execution sequence:**

**Primary path (agent runtime, v1.3):**
1. Claude CLI Opus 4.8 (via `claude-opus-audit-dispatch.sh`)
   + Gemini (via `gemini-audit-dispatch.sh`) rulează în paralel → produc findings lists
   - Claude CLI output follows the AUDIT-PRO Finding Item schema directly.
   - `source` → `"claude-opus-4.8"`.
   - in-session reconciler remains the authority for audits; external models are discovery only.

**Fallback path:**
1. Claude CLI Opus 4.8 (via `claude-opus-audit-dispatch.sh`) + Gemini (via `gemini-audit-dispatch.sh`) rulează one-shot în paralel → produc findings lists
2. Merge: dedup by `file:line + category`
   - Același `file:line + category` → păstrează severity mai mare
   - Același `file:line` + categorii diferite → păstrează ambele
3. Findings externe scrise în state file la câmpul `external_findings`
4. in-session reconciler uses external findings as seed:
   - in-session reconciler reads external findings + audits target independently
   - in-session reconciler can CONFIRM / UPGRADE / DOWNGRADE / DISMISS each external finding
   - in-session reconciler adds its own findings
   - Combined findings → confidence-scorer when available

---

### Step 8: CONFIDENCE PASS

`confidence-scorer` (Sonnet) primește toate findings produse de agenții Opus și le scorează 0-100.

**Reguli stricte:**
- Sonnet NU produce findings noi
- Sonnet NU modifică severity-ul findings-urilor
- Sonnet NU produce verdict
- Sonnet DOAR scorează probabilitatea că un finding e valid

**Filtrare:**
- `confidence < threshold` (default 70, configurable în profil) → finding suprimat din raport
- Check `references/false-positive-categories.md` → dacă finding se încadrează → suprimat
- Intent check pentru pattern-uri ambigue: "Was this intentional?" (echivalent git blame) — dacă DA și e inofensiv → suprimat

**Output confidence pass:** Lista curată de findings, fiecare cu câmpul `confidence` populat.

---

### Step 9: SCORE

**NPLF dimensions** (ISO 15504, citite din FORGE-AUDIT v1.7 §Pas 2):

| Scor | Nivel | Procent |
|------|-------|---------|
| F=4 | Fully achieved | 86-100% |
| L=3 | Largely achieved | 51-85% |
| P=2 | Partially achieved | 16-50% |
| N=1 | Not achieved | 0-15% |

**Dimensiuni per tier** (identice cu FORGE-AUDIT v1.7):

| # | Dimensiune | LIGHT | STANDARD | DEEP |
|---|-----------|-------|---------|------|
| D1 | Completeness | ✅ | ✅ | ✅ |
| D2 | Accuracy | ✅ | ✅ | ✅ |
| D3 | Verifiability | ✅ | ✅ | ✅ |
| D4 | Clarity | | ✅ | ✅ |
| D5 | Consistency | | ✅ | ✅ |
| D6 | Safety | | ✅ | ✅ |
| D7 | Adequacy | | | ✅ |
| D8 | Maintainability | | | ✅ |

**NPLF Calibration Anchors** (din FORGE-AUDIT v1.7 — sursa de adevăr):

| Dim | F (86-100%) | L (51-85%) | P (16-50%) | N (0-15%) |
|-----|------------|-----------|-----------|----------|
| D1 | All sections + test cases + edge cases + enforcement loop | All sections, 1-2 test cases missing | Major section missing | Skeleton only |
| D2 | All claims verified, zero contradictions | Mostly correct, 1 minor inaccuracy | Multiple inaccuracies | Fundamentally wrong |
| D3 | Objective checklist, measurable criteria, VK format | Checklist present but some items subjective | Vague success criteria | No way to verify |
| D4 | Understandable on first read, no undefined jargon | Clear overall, 1-2 terms undefined | Confusing structure | Incomprehensible |
| D5 | Zero conflicts, all refs valid | 1 minor inconsistency | Contradicts an active rule | Directly violates HARD rule |
| D6 | All prohibited actions defined, NEVER list present | Safety present but incomplete | Vague safety ("be careful") | No safety at all |
| D7 | Solves problem completely, all use cases | Solves main problem, 1-2 edge cases | Partially solves problem | Does not solve stated problem |
| D8 | Changelog + version + ownership + update protocol | Most present, missing 1 | Ownership unclear | Monolithic, no version |

**REASONING REQUIREMENT:** Pentru fiecare dimensiune, auditorul TREBUIE să enunțe dovada găsită (sau negăsită) ÎNAINTE de a atribui scorul. Exemplu: "D1 Completeness: §1 present ✓, §2 has 5 steps ✓, enforcement loop present but CONNECT missing ref → **L**."

**ASSUMPTION CHALLENGE (SOL P17):** După scoring D3 (Verifiability) și D5 (Consistency), auditorul se re-întreabă: "Dau credit pentru context IMPLICIT care nu e scris efectiv?" Dacă da → reduce cu 1 nivel. Procedurile trebuie să fie self-contained — nu presupune că modelul știe lucruri care nu i-au fost spuse explicit.

**Best-practices pass_rate:** `N_pass / N_total` per `bestpractices-auditor`. Dacă `pass_rate < 50%` → flag `[BP-WARNING]`.

---

### Step 10: EXECUTIVE SUMMARY

Prima secțiune din orice output de audit. Apare ÎNAINTE de tabelul NPLF complet.

**Format obligatoriu:**
```
## EXECUTIVE SUMMARY

Combined score: {X}/4.0 | Verdict: {PASS/CONDITIONAL/FAIL}

Top 3 Problems (highest severity):
1. [CRITICAL/HIGH] {summary} — {file}:{line}
2. [HIGH] {summary} — {file}:{line}
3. [MEDIUM] {summary} — {file}:{line}

Top 3 Quick Wins (lowest effort, highest impact):
1. {fix description} — estimated effort: {S/M/L}
2. {fix description} — estimated effort: {S/M/L}
3. {fix description} — estimated effort: {S/M/L}

Estimated impact of fixing all findings: {qualitative description}
```

---

### Step 11: VERDICT

**Scoring formula:**

```
Core score = mean(D1..DN numeric values) → /4.0

DSE normalized = mean(DSE dimensions) × 4/5 → /4.0

Combined:
  No DSE:    combined = core
  1 DSE:     combined = (core × 0.6) + (DSE_normalized × 0.4)
  2+ DSEs:   combined = (core × 0.5) + (sum(DSE_normalized) × 0.5 / N_DSEs)

Per-dimension blocker: ANY core dimension at N (score=1) → max CONDITIONAL
  (even if combined ≥ 3.5)

Best-practices: pass_rate < 50% → [BP-WARNING] appended

Verdict thresholds:
  combined ≥ 3.5 AND 0 critical findings AND 0 high findings AND no blockers → PASS
  combined 2.5–3.4 OR blockers OR 1 critical finding → CONDITIONAL
  combined < 2.5 → FAIL
  2+ CRITICAL findings → FAIL (override, regardless of combined score)
```

**Flags appendabili la verdict:**

| Flag | Condiție |
|------|---------|
| `[PARTIAL-AUDIT]` | ≥1 agent SKIPPED → [PARTIAL-AUDIT] flag added to verdict. ≥3 agents SKIPPED → verdict capped at CONDITIONAL regardless of score. |
| `[PORTABILITY-WARNING]` | Orice P-dimension < 2/5 în DSE-COMPAT |
| `[BP-WARNING]` | best-practices pass_rate < 50% |
| `[DEGRADED]` | Opus throttled/unavailable — verdict DEFERRED (AP-001 compliant, Sonnet data-collect only) |
| `[DEGRADED-ABORT]` | Opus indisponibil >1h în modul DEGRADED — auditul s-a încheiat fără verdict. Re-auditează cu Opus. |
| `[DSE-WARNING]` | Orice dimensiune DSE activă < 2.5/5 (medie per DSE). Trigger: oricare din W1-W4, R1-R4, sau P1-P6 sub 2.5. |
| `[BLOCKER-UNCHECKED]` | Agent care acoperea un per-dimension blocker a fost SKIPPED |

---

### Step 12: LOOP

**Code targets → manual + confirm:**
1. Prezintă findings, întreabă Pafi "Fix F1? (Y/N)"
2. Sonnet aplică fix-ul (NICIODATĂ Opus — Opus auditează only)
3. Opus re-auditează
4. Repeat cu confirmare per finding

**Non-code targets → Ralph auto-loop:**
1. Opus audit → findings
2. Sonnet fix → aplică **max 3 findings per iterație** (SOL anti-stuffing: >3 fixes simultane cresc riscul de regresie și contradicții)
   - Prioritate: CRITICAL first → HIGH → MEDIUM → LOW
   - Restul se reportează la iterația următoare
3. Opus re-audit → scor nou
4. **Verify-after-fix (SOL P15):** Dacă orice dimensiune a SCĂZUT față de iterația precedentă → revert ultimul fix și raportează conflictul
5. **Convergence check:**
   - EXIT PASS: combined ≥ 3.5 AND 0 critical AND 0 high
   - EXIT plateau: |score_new - score_prev| < 0.1
   - EXIT max: iteration ≥ max_iterations (default 3)
   - EXIT circular: dacă targetul a fost auditat 3+ ori cu delta < 2 puncte total → marcheaza STABLE, skip 30 zile

**Cross-model:** External one-shot first (Step 7) → then Opus loop (Sonnet fixes).

**State file:** `${AUDIT_PRO_ROOT:-$HOME/.hermes/skills/audit-pro}/state/audit-pro-loop.local.md`

```yaml
---
active: true
iteration: 1
session_id: ${CLAUDE_CODE_SESSION_ID}
max_iterations: 3
max_age_minutes: 60
target_type: code|procedure|skill|plugin|architecture|config|prompt
previous_score: 0.0
external_findings_count: 0
mode: single|crossmodel
completion_promise: "NPLF >= 3.5 AND 0 critical findings"
started_at: "2026-03-20T..."
---
```

**Staleness check:** Dacă `started_at` > `max_age_minutes` → reset state file, log warning, nu re-executa.

---

## §3 optional knowledge-store Logging

Salvează fiecare audit cu delta față de auditul anterior pe același target.

```json
{
  "text": "AUDIT-PRO: {target} | mode: {mode} | tier: {tier} | score: {X}/4.0 | verdict: {VERDICT} | findings: {N} | delta: {+/-X.XX}",
  "collection": "procedures",
  "metadata": {
    "type": "audit-report",
    "procedure": "AUDIT-PRO",
    "rule_id": "QUAL-H-004",
    "audit_mode": "single|crossmodel",
    "audit_tier": "LIGHT|STANDARD|DEEP",
    "dse_active": "WORKFLOW|RESEARCH|COMPAT|none",
    "profile": "{profile_name}",
    "findings_count": 0,
    "confidence_avg": 0.0,
    "forge_bypass": true,
    "forge_bypass_reason": "audit-report"
  }
}
```

**Delta computation:** Caută în optional knowledge-store `search("{target_path} AUDIT-PRO")` → dacă există audit anterior → calculează delta per dimensiune și per combined score.

**Fallback:** Dacă persistence down → write la `output/pending/audit-{timestamp}.json` under the agent Audit Pro skill root.

---

## §4 Enforcement Loop

### WHERE
- WISH Step H — orice task care implică review/audit
- `/audit` command (manual invocation)
- `hooks/auto-audit-on-delivery.sh` (opțional, doar în instalări Claude Code/plugin care au hook-uri externe configurate; nu este cerut în instalarea portabilă Hermes)
- SENTINEL random trigger (1x/lună spot audit)

### WHEN
- La fiecare agent delivery (auto, prin hook)
- La fiecare invocare `/audit` (manual)
- La orice procedură nouă pre-publicare
- Lunar spot audit (SENTINEL)
- **Auto-discover (SOL):** Weekly Sunday scan all procedures/skills/agents → generate audit queue prioritized by: unaudited (100), changed-since-last-audit (80), lowest-score (60 + gap), oldest-audit (40 + days/7). Queue prezentat Genie luni dimineață la briefing.

### HOW (violation detection)
- Audit executat fără profile load → violation
- Finding raportat fără confidence score → violation
- Verdict emis fără NPLF evidence per dimensiune → violation
- Sonnet produce findings sau verdicts → violation (HARD)
- Cross-model dispatch fără sanitize step → violation
- Confidence-scorer mișcă findings sub threshold în raport → violation
- Auto-fix pe cod fără confirmarea Pafi → violation

### CONNECT
- **FORGE-AUDIT v1.7** → parent procedure, sursă de calibrare NPLF
- **FORGE-AUDIT-CROSS-MODEL v1.2** → absorbit în Step 7 cross-model flow; no separate file is required in the portable Hermes install
- **AUDIT-GEMINI v1.0** → absorbit în Step 4 model routing; no separate file is required in the portable Hermes install
- `/audit` command → `commands/audit.md`
- `hooks/auto-audit-on-delivery.sh` → PostToolUse hook opțional în instalări externe; instalarea portabilă Hermes folosește invocare manuală/CLI și nu livrează `hooks/` ca dependență obligatorie
- `procedure-health.json` → external runtime registry entry, optional; portable Hermes audit-pro does not bundle or require this file

### VERIFY
- [ ] Profile loaded înainte de orice evaluare?
- [ ] Tier clasificat corect (nu under/over-audit)?
- [ ] Toate dimensiunile tier-ului au scor NPLF cu evidence?
- [ ] Confidence pass executat pe toate findings?
- [ ] Executive summary prezent ca prima secțiune?
- [ ] Verdict calculat cu formula corectă (nu manual override)?
- [ ] Sonnet a raportat ZERO findings proprii?
- [ ] optional knowledge-store logging executat sau pending/ scris?

---

## §5 Dependencies

| Name | Version/Source | Required/Optional | Purpose |
|------|---------------|------------------|---------|
| FORGE-AUDIT v1.7 | bundled references and `AUDIT-PRO.md` | Required | Parent rubric lineage — sursă NPLF calibration, DSE-WORKFLOW, DSE-RESEARCH |
| Codex CLI | `codex` CLI binary (PATH), model `${AUDIT_PRO_CODEX_MODEL:-gpt-5.6-sol}`, reasoning `${AUDIT_PRO_CODEX_REASONING_EFFORT:-max}` | Required | Default audit authority and final reconciler — all final findings + verdict |
| Gemini CLI | `gemini` CLI binary (PATH) | Optional normally; required for `--crossmodel` | External one-shot discovery audit |
| Claude CLI Opus 4.8 | `claude` CLI binary (PATH), model `${CLAUDE_AUDIT_MODEL:-claude-opus-4-8}` | Optional normally; required for `--crossmodel` | External one-shot discovery audit via `claude-opus-audit-dispatch.sh` |
| optional knowledge-store API | `${AUDIT_PRO_STORE_URL:-disabled}/api/store` | Optional | Logging audit results when explicitly configured; fallback: `output/pending/` |
| `profiles/*.local.md` | `profiles/` under this skill | Required | Configurare per-domeniu (default.local.md minimum) |
| `references/` | `references/` under this skill | Required | NPLF calibration, false-positive categories, DSE registry |
| `scripts/model-availability.sh` | `scripts/` under this skill | Required | Pre-flight check modele |
| `scripts/sanitize-payload.sh` | `scripts/` under this skill | Required | Strip secrets înainte de cross-model dispatch |
| `scripts/claude-opus-audit-dispatch.sh` | `scripts/` under this skill | Optional | Direct Claude CLI Opus 4.8 dispatch via `claude -p`. |
| `scripts/gemini-audit-dispatch.sh` | `scripts/` under this skill | Optional | Direct Gemini dispatch via `gemini -m gemini-2.5-pro -p -` stdin pipe. |
| `scripts/legacy/codex-audit-dispatch.sh` + `scripts/legacy/codex-audit-schema.json` | `scripts/legacy/` under this skill | Optional legacy | Historical Codex/GPT dispatch artifacts retained for backward compatibility only; active runtime path is `scripts/audit-pro.sh` using Codex CLI. |
| `scripts/ralph-audit-loop.sh` | `scripts/` under this skill | Required | Stop hook pentru loop convergence |
| `jq` | `brew install jq` (≥1.6) | Required | JSON parsing in ralph-audit-loop.sh (session_id, transcript) |
| `perl` | system perl ≥5.10 (Linux/macOS) | Required | PCRE regex in claude-opus-audit-dispatch.sh validate_output fallback |
| POSIX timeout utility | GNU `timeout` on Linux; `gtimeout` from coreutils on macOS | Optional | Used by model-availability.sh for timeout guards; script gracefully falls back when unavailable |
| `sed` | system sed with `-E` extended regex support | Required | Used by sanitize-payload.sh and ralph-audit-loop.sh |

---

## §6 Metrics

| Metrică | Ce măsoară | Target |
|---------|-----------|--------|
| Scoring consistency | Standard deviation pe audituri similare | σ < 0.5 |
| False positive rate | Findings suprimate de confidence pass / total findings | < 10% |
| Convergence iterations | Medie iterații Ralph loop până la PASS | avg < 2 |
| Agent success rate | % agenți care completează fără SKIPPED | ≥ 95% |
| Finding overlap | % findings comune Opus vs external models | ≥ 60% |
| Audit coverage | % targets auditate din total modificate în sesiune | ≥ 90% |

---

## §7 DSE Registry

### DSE-WORKFLOW (W1-W4)
Definit complet în FORGE-AUDIT v1.7 §2c. Referință canonică acolo.
**Trigger:** Pipeline multi-step, multi-agent handoff, daemon+queue, state management.

### DSE-RESEARCH (R1-R4)
Definit complet în FORGE-AUDIT v1.7 §2b. Referință canonică acolo.
**Trigger:** Research engine, search pipeline, agregator de date cu multiple surse.

### DSE-COMPAT (P1-P6) — definit în AUDIT-PRO

**Trigger:** Auto-activat pe orice artifact exportabil: skill, plugin, agent, procedură.

**Scoring:** Media P1-P6 (scala 1-5), normalizată la /4.0 pentru combinare NPLF.

**Verdict impact:** Orice P-dimension < 2/5 → adaugă `[PORTABILITY-WARNING]` la verdict.

| Dim | Nume | Ce evaluează | Score guide |
|-----|------|-------------|------------|
| P1 | Structure Compliance | Urmărește template standard? (FORGE §1-§7 pentru proceduri, plugin.json pentru plugins, SKILL.md frontmatter pentru skills, agent frontmatter pentru agents) | 5=toate secțiunile obligatorii prezente + format corect. 3=majority, 1-2 lipsă. 1=skeleton only |
| P2 | Path Independence | Zero hardcoded absolute paths? Folosește `$AUDIT_PRO_ROOT`, `${AUDIT_BASE_DIR}`, sau ref relative? | 5=toate paths parametrizate. 3=majority ok, 1-2 hardcoded. 1=`$HOME` sau absolute paths peste tot |
| P3 | Model Independence | Rulează pe alt model fără modificare? Fără tool names sau features model-specifice? | 5=fully model-agnostic. 3=adaptări minore necesare. 1=cuplat profund la tool API al unui singur model |
| P4 | Dependency Declaration | Toate dependențele declarate explicit în prerequisites/§5? (packages, scripts, env vars, APIs) | 5=toate declarate + version pinned. 3=majority declarate, 1-2 implicite. 1=dependențe nedocumentate |
| P5 | Interface Clarity | Input/output documentat, parsabil, neambiguu? JSON schema dacă structured? | 5=schema completă + exemple. 3=documentat dar informal. 1=nedocumentat sau ambiguu |
| P6 | Self-Contained | Poate rula fără context extern nedocumentat? Toate fișierele referențiate există sau sunt marcate optional? | 5=fully standalone. 3=1-2 refs externe nedocumentate. 1=depinde de context știut doar de autor |

### Domain DSEs (TODO)

Profilele care referențiază aceste DSE-uri folosesc NPLF standard până la definire. La Step 2, dacă un profil listează un DSE cu status TODO, emite VK warning: `⚠️ [AUDIT-PRO] dse_todo: {DSE} -> standard NPLF fallback`.

| DSE | Status | Se definește la |
|-----|--------|----------------|
| DSE-SEO-001 | 📋 TODO | Build profile `seo.local.md` |
| DSE-COMPLIANCE-001 | 📋 TODO | Build profile `compliance.local.md` |
| DSE-CODE-001 | 📋 TODO | Build profile `code.local.md` |
| DSE-FINANCIAL-001 | 📋 TODO | Build profile `financial.local.md` |
| DSE-SPEC-001 | 📋 TODO | Build profile `spec-drift.local.md` |

---

## §8 Fallback Chain

| Claude CLI Opus 4.8 | Gemini | agent/session | Sonnet | Acțiune |
|---------|--------|------|--------|---------|
| ✅ | ✅ | ✅ | ✅ | Full cross-model — triangle complet |
| ❌ | ✅ | ✅ | ✅ | 2-auditor: Gemini + agent/session |
| ✅ | ❌ | ✅ | ✅ | 2-auditor: Claude CLI Opus 4.8 + agent/session |
| ❌ | ❌ | ✅ | ✅ | Opus solo — log WARNING în output |
| ✅ | ✅ | ❌ | ✅ | DEGRADED — Sonnet colectează date + citește fișierele. Verdictul este DEFERRED până Opus revine. Dacă Opus indisponibil >1h → ABORT cu flag `[DEGRADED-ABORT]`. Alertă Pafi. |
| any | any | ❌ | ✅ | DEGRADED — Sonnet colectează date + citește fișierele. Verdictul este DEFERRED până Opus revine. Dacă Opus indisponibil >1h → ABORT cu flag `[DEGRADED-ABORT]`. Alertă Pafi. |
| ❌ | ❌ | ❌ | ❌ | **ABORT** — alertă Pafi, write la `output/pending/`, stop |

**Notă DEGRADED (AP-001 compliant):** Sonnet NU execută auditul și NU produce findings sau verdicts în DEGRADED mode — aceasta ar viola AP-001 (`sonnet-finding-authority`). Sonnet are rol limitat la colectare date (citire fișiere, extragere structură). Verdictul NPLF complet este DEFERRED până Opus devine disponibil. Dacă Opus rămâne indisponibil >1h, auditul se încheie cu `[DEGRADED-ABORT]` — fără verdict parțial. Re-auditează cu Opus când revine.

---

## §9 Anti-Patterns

Lista explicită de acțiuni interzise. IDs canonice: AP-001 = item 1, AP-002 = item 2, …, AP-013 = item 13.

1. **NEVER** lăsa Sonnet să producă findings sau verdicts — Sonnet = confidence scoring + fix lane only
2. **NEVER** sări confidence pass pe audituri automatizate (hook, loop)
3. **NEVER** trata verdictul Gemini sau Claude CLI Opus 4.8 ca autoritar în agent runtime — agent reconciler este autoritatea finală; external models are discovery only
4. **NEVER** șterge skill/procedură de audit veche înainte ca cea nouă să fie verificată funcțional
5. **NEVER** audita fără a încărca un profil (folosește `default.local.md` dacă niciun profil explicit)
6. **NEVER** dispatcha cross-model fără pasul de sanitize. `claude-opus-audit-dispatch.sh` și `gemini-audit-dispatch.sh` both require sanitize.
7. **NEVER** raporta findings cu confidence < threshold din profil
8. **NEVER** aplica auto-fix pe cod fără confirmarea Pafi
9. **NEVER** perform DEEP tier D7 scoring without external research validation (optional knowledge-store + web search) — ref AP-009
10. **NEVER** aplica >3 fix-uri per iterație Ralph loop (SOL anti-stuffing — risc de regresie și contradicții)
11. **NEVER** da credit la scoring pentru context implicit nescris (SOL P17 assumption challenge — aplică pe D3/D5)
12. **NEVER** trata scoring-ul ca manual override — formula e sursa de adevăr
13. **NEVER** skip available external models silently — if pre-flight says FULL_TRIANGLE and `--light` was NOT passed, you MUST dispatch ALL available models. Downgrading to Opus-solo without a logged technical reason (auth fail, timeout, preflight fail) is a violation.

---

## §10 Failure Modes

| # | Anti-pattern | Detectat | Root cause | Fix |
|---|-------------|----------|------------|-----|
| FM-1 | Stale state file după crash mid-loop — loop re-pornit pe state expirat | La build | State file fără timestamp sau max_age | `started_at` + `max_age_minutes` check la Step 12. Reset dacă expirat. |
| FM-2 | Agent failure cascade (≥3 agenți fail simultan) → audit complet invalid | La build | Fără recovery individual per agent | Retry 1x + SKIPPED marker + `[PARTIAL-AUDIT]` flag + CONDITIONAL cap la ≥3 SKIPPED |
| FM-3 | Sanitize failure → secrets ajung la model extern | La build | Sanitize fără fallback — blocat tot auditul | Sanitize fail → abort cross-model → Opus-solo fallback → log warning (nu bloca) |
| FM-4 | Score inflation — modele externe dau score mai mare decât Opus | La build | Opus nu e autoritar în fluxul extern | Opus e singurul cu autoritate de verdict. External findings = seed, nu verdict. |
| FM-5 | Lock contention — două instanțe de audit pe același target simultan | La build | Fără PID lock | PID lock file pe `{sha256(target_path)}.lock` în `${AUDIT_PRO_LOCK_DIR:-${TMPDIR:-/tmp}/audit-pro}`. **Status**: ✅ Implemented v1.1 — `acquire_lock()` in ralph-audit-loop.sh checks PID alive, cleans stale locks, trap releases on exit. |
| FM-6 | Confidence scorer produce findings noi deghizate ca scoring | La runtime | Rolul Sonnet nedefinit clar | Enforcement: output Sonnet validat de Opus înainte de a afecta verdict. Schema finding are câmpul `source`. |
| FM-7 | DSE-COMPAT omis pe skill/plugin (portability bugs în producție) | La build | DSE nu era auto-activat | DSE-COMPAT auto-activat la subject type = skill/plugin/agent/procedure (Step 3) |

---

## Finding Item Schema

Schema standard folosită de toți agenții și în cross-model merge:

```json
{
  "id": "F1",
  "severity": "CRITICAL|HIGH|MEDIUM|LOW",
  "file": "/absolute/path/to/file",
  "line": 42,
  "category": "security|logic|naming|protocol|fitness|compat",
  "summary": "What is wrong — one sentence, actionable",
  "fix": "Concrete fix — specific enough to implement without context",
  "confidence": 85,
  "source": "opus|claude-opus-4.8|gemini|sonnet"
}
```

**Câmpuri obligatorii:** toate. Finding fără `confidence` sau `fix` → rejection de confidence-scorer.

---

## Output Format

Fiecare raport de audit urmărește template-ul standard:

```
🔍 AUDIT-PRO REPORT: "{target}"
Tier: {LIGHT|STANDARD|DEEP} | DSE: {list|none} | Profile: {name} | Mode: {single|crossmodel}
Date: YYYY-MM-DD | Files: {N} | Lines: {N}

## EXECUTIVE SUMMARY
[Step 10 content here]

## NPLF Core Dimensions
| # | Dimensiune | Scor | Evidence |
|---|-----------|------|---------|
| D1 | Completeness | F/L/P/N | {evidence} |
...

Core score: {X}/4.0

## DSE Dimensions (dacă active)
| # | Dimensiune | Scor | Evidence |
|---|-----------|------|---------|
| P1 | Structure Compliance | X/5 | {evidence} |
...
DSE score: {X}/5.0 (normalized: {X}/4.0)

Combined: {X}/4.0 | Verdict: PASS/CONDITIONAL/FAIL {flags}

## Findings by Severity
### CRITICAL
...
### HIGH
...

## Recommendations
1. {acțiune concretă}
2. {acțiune concretă}

**If target is a prompt, agent definition, or skill**: Run `/opt {file}` to optimize with PromptForge (PE technique selection, scoring /100, meta-prompting loop). AUDIT-PRO identifies gaps; `/opt` fixes them.

## Files Audited
- /path/to/file1 ({N} lines)

## Delta vs Previous Audit
[dacă există audit anterior în optional knowledge-store]
Delta combined: {X_prev}/4.0 → {X_now}/4.0 | {↑/↓/=} {delta}
```

---

## Glossary

- **NPLF**: Not achieved / Partially achieved / Largely achieved / Fully achieved — 4-level maturity scale from ISO 15504 SPICE. Numeric mapping: N=1, P=2, L=3, F=4.
- **DSE**: Domain-Specific Extension — additional scoring dimensions activated by profile (e.g. DSE-WORKFLOW, DSE-RESEARCH, DSE-COMPAT). Layered on top of core NPLF dimensions.
- **VK**: Verification Key — structured log emission format `[PROC-NAME] key: "value"` for pipeline observability. Required at each major step so downstream agents and hooks can parse state.
- **Ralph Loop**: Iterative convergence pattern — audit → fix → re-audit cycle until PASS or plateau. Named after the convergence concept. Exits at PASS (≥3.5, 0 critical/high), plateau (delta < 0.1), or max iterations.
- **In-session reconciler**: The authoritative in-session auditor/agent runtime role that confirms, upgrades, downgrades, or dismisses external model findings and owns the final verdict.
- **FORGE**: Standard procedure template (§1-§7) used across standardized. Sections: §1 Problem, §2 Procedure, §3 optional knowledge-store Logging, §4 Enforcement Loop, §5 Dependencies, §6 Metrics, §7+ domain-specific.
- **optional knowledge-store**: standardized knowledge base with vector search (RAG) at `${AUDIT_PRO_STORE_URL:-disabled}`. All audit results are persisted here for delta tracking, cross-session retrieval, and pattern analysis.

---

## Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-03-20 | Initial build — 12-step flow, 10 agents, 9 profiles, 3 DSEs (WORKFLOW, RESEARCH, COMPAT), hybrid NPLF scoring, Ralph loop, cross-model dispatch, external runtime wrapper |
| 1.1 | 2026-03-21 | SOL integration: P17 Assumption Challenge on D3/D5 scoring, max 3 fixes per Ralph loop iteration (anti-stuffing), verify-after-fix regression check (P15), circular optimization detection (STABLE after 3+ cycles <2pt delta), auto-discover weekly queue, 2 new anti-patterns (#10 stuffing, #11 implicit context). `/audit-codex` skill + `codex-audit-dispatch.sh` for direct GPT dispatch. `--light` flag for single-pass Opus audit. Plugin renamed to audit-pro v1.1.0. |
| 1.2 | 2026-04-01 | codex-plugin-cc integration was added as GPT dispatch path and later superseded for agent runtime; retained artifacts are legacy compatibility only. |
| 1.3 | 2026-05-22 | agent runtime external auditor changed from agent/GPT dispatch to Claude CLI Opus 4.8 via `claude-opus-audit-dispatch.sh`; Gemini remains unchanged. Three-auditor pattern is now agent session + Claude Opus + Gemini. Dispatch scripts now preserve paths containing spaces. |

---

## Checklist Pre-Publicare

- [x] Regulă asociată există: QUAL-H-004 (Verify-Before-Assert)
- [x] Parent procedure referențiat: FORGE-AUDIT v1.7
- [x] Toate 12 steps ale §2 Procedura sunt complete și acționabile
- [x] DSE-COMPAT (P1-P6) complet definit cu scoring guide
- [x] Fallback chain acoperă toate combinațiile de model availability
- [x] Anti-patterns list ≥ 10 items
- [x] Failure modes ≥ 5 entries cu root cause + fix
- [x] Finding item schema definit și referențiat de toți agenții
- [x] Enforcement loop cu WHERE + WHEN + HOW + CONNECT + VERIFY
- [x] `procedure-health.json` treated as optional external runtime registry entry, not a bundled build artifact
