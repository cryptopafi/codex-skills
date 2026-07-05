---
name: default
dimensions_emphasis: [D1, D2, D3, D6]
dse_extensions: []
confidence_threshold: 70
auto_loop: false
max_iterations: 3
critical_patterns: []
best_practices_source: references/
compatibility_targets: [hermes, portable-skill]
false_positive_categories: [pre-existing, linter-handled, intentional]
per_dimension_blockers: {D6: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---

# default Audit Profile

Portable Audit Pro profile bundled with the Hermes skill install.

`dse_extensions: []` means no profile-forced DSEs. It does not disable
AUDIT-PRO.md auto-detection; skills/plugins/procedures still activate
DSE-COMPAT when the target type qualifies.
