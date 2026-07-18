# Audit Pro Portable Skill

A unified, multi-model audit system for code, procedures, skills, plugins, and architecture — with Ralph loop convergence, confidence filtering, cross-model dispatch, and DSE-COMPAT portability checks.

## Installation

Install the complete folder under a supported skill root and verify with `scripts/audit-pro.sh --help`.

Skill symlink (for model-invocable auto-trigger):

No symlink to external procedure stores is required.

## Quick Start

```bash
# Audit a procedure
/audit ./procedure.md

# Audit with a profile
/audit --profile default ./agent-or-skill/

# Audit in cross-model mode (Codex authority + Claude CLI + Ollama Cloud GLM 5.2 discovery)
/audit m4-546 --crossmodel

# Audit with portability check (DSE-COMPAT)
/audit --profile default $AUDIT_PRO_ROOT/SKILL.md

# Run the lower-level Ralph loop helper when fixes are explicitly authorized
bash "$AUDIT_PRO_ROOT/scripts/ralph-audit-loop.sh" --help
```

## Audit Types

| Type | Flag / Auto | Target | DSE Active |
|------|-------------|--------|-----------|
| `code` | `--type code` or auto-detect | `.js .ts .py .sh` files | DSE-CODE-001 |
| `procedure` | `--type procedure` or `.md` with FORGE sections | Procedure `.md` files | DSE-WORKFLOW |
| `skill` | `--type skill` or `SKILL.md` filename | Skill `.md` files | DSE-COMPAT |
| `plugin` | `--type plugin` or `plugin.json` present | Plugin directories | DSE-COMPAT |
| `architecture` | `--type arch` | Multi-file systems, agent dirs | DSE-WORKFLOW + DSE-COMPAT |
| `best-practices` | `--type bestpractices` | Any artifact | DSE per domain |
| `config` | `--type config` or `.json .plist .env` | Config files | — |
| `prompt` | `--type prompt` or `SOUL.md` pattern | Agent prompts, system prompts | — |
| `portability` | `--type portability` or `--profile openclaw` | Any exportable artifact | DSE-COMPAT (all P1-P6) |

## Agents

| Agent | Model | Color | Role |
|-------|-------|-------|------|
| `procedure-auditor` | Codex authority | blue | FORGE structure, enforcement loops, VK completeness |
| `code-auditor` | Codex authority | red | Logic, security, shell compatibility, three-source reconciliation |
| `skill-auditor` | Codex authority | cyan | Trigger accuracy, progressive disclosure, description quality |
| `plugin-auditor` | Codex authority | green | plugin.json, path independence, `$AUDIT_PRO_ROOT` usage |
| `architecture-auditor` | Codex authority | magenta | Systemic risk, maintainability, big-picture adequacy |
| `bestpractices-auditor` | Codex authority | yellow | Training library comparison, pass_rate%, relative benchmarking |
| `config-auditor` | Codex authority | cyan | Accuracy, env vars, invariant equations, path correctness |
| `prompt-auditor` | Codex authority | cyan | Clarity, injection resistance, system prompt quality |
| `silent-failure-auditor` | Codex authority | yellow | Swallowed errors, missing logging, empty catch blocks |
| `confidence-scorer` | Codex internal pass | blue | Second-pass confidence scoring; no new findings |

## Profile System

Profiles are `.local.md` files with YAML frontmatter. Drop them in `$AUDIT_PRO_ROOT/profiles/`.

```yaml
---
name: my-profile
dimensions_emphasis: [logic, safety, fitness]
dse_extensions: [DSE-WORKFLOW, DSE-COMPAT]
confidence_threshold: 75
auto_loop: true
max_iterations: 3
per_dimension_blockers: {safety: "N", logic: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---
Description of what this profile audits and emphasizes.
```

Activate with: `/audit --profile my-profile <target>`

Built-in profiles: `default`, `nexusos`, `openclaw`, `seo`, `compliance`, `code`, `financial`, `research`, `spec-drift`.

## Ralph Loop Convergence

When a non-code target scores below 3.5 or has critical/high findings, the bundled helper (`scripts/ralph-audit-loop.sh`) controls convergence where explicitly invoked. Convergence exits when:

- Score ≥ 3.5 AND 0 critical AND 0 high findings (PASS)
- Score delta between iterations < 0.1 (plateau)
- Iteration count reaches `max_iterations` (default: 3)

Code targets require explicit Pafi confirmation before looping (`pafi_confirmed: true` in state file).

## external runtime Compatibility

The agent-local skill is self-contained. External wrappers are out of scope unless explicitly imported as separate standardized skills.

Path base: `${AUDIT_BASE_DIR}` (defaults to `$AUDIT_PRO_EXPORT_DIR/`).

Limitations: external discovery lanes run sequentially in this wrapper; no auto-audit hook; manual Ralph loop.

## Known Limitations

- ✅ FM-5 PID lock implemented in v1.1 (`ralph-audit-loop.sh`). Concurrent audits on the same target are guarded by `acquire_lock()` with PID-alive check and stale lock cleanup.

## References

- Core procedure: `AUDIT-PRO.md`
- FORGE-AUDIT v1.7: DEPRECATED — fully absorbed into AUDIT-PRO v1.1
- DSE-COMPAT rubric (P1-P6): `references/dse-registry.md`
- NPLF calibration: `references/nplf-calibration.md`
- False-positive categories: `references/false-positive-categories.md`
- Anti-patterns: `references/anti-patterns.md`
