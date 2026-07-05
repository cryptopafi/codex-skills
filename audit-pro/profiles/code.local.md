---
name: code
dimensions_emphasis: [D2, D3, D6, D8]
dse_extensions: [DSE-WORKFLOW]
confidence_threshold: 70
auto_loop: false
max_iterations: 3
critical_patterns: ["unredacted secret", "silent failure", "missing timeout", "unsafe eval"]
best_practices_source: references/
compatibility_targets: [hermes, portable-skill]
false_positive_categories: [pre-existing, linter-handled, intentional]
per_dimension_blockers: {D6: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---

# code Audit Profile

Portable Audit Pro profile bundled with the Hermes skill install.
