---
name: architecture
dimensions_emphasis: [D1, D2, D7, D8]
dse_extensions: [DSE-WORKFLOW, DSE-COMPAT]
confidence_threshold: 70
auto_loop: false
max_iterations: 3
critical_patterns: ["single point of failure", "undefined owner", "missing rollback", "unbounded queue"]
best_practices_source: references/
compatibility_targets: [hermes, portable-skill]
false_positive_categories: [pre-existing, linter-handled, intentional]
per_dimension_blockers: {D6: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---

# architecture Audit Profile

Portable Audit Pro profile bundled with the Hermes skill install.
