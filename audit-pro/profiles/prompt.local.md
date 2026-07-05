---
name: prompt
dimensions_emphasis: [D1, D3, D4, D6]
dse_extensions: []
confidence_threshold: 70
auto_loop: false
max_iterations: 3
critical_patterns: ["prompt injection", "secret disclosure", "unbounded tool use", "missing output contract"]
best_practices_source: references/
compatibility_targets: [hermes, portable-skill]
false_positive_categories: [pre-existing, linter-handled, intentional]
per_dimension_blockers: {D6: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---

# prompt Audit Profile

Portable Audit Pro profile bundled with the Hermes skill install.
