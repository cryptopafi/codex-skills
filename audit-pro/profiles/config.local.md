---
name: config
dimensions_emphasis: [D2, D5, D6]
dse_extensions: [DSE-COMPAT]
confidence_threshold: 70
auto_loop: false
max_iterations: 3
critical_patterns: ["plaintext secret", "world-writable", "hardcoded absolute path", "missing fallback"]
best_practices_source: references/
compatibility_targets: [hermes, portable-skill]
false_positive_categories: [pre-existing, linter-handled, intentional]
per_dimension_blockers: {D6: "N"}
fix_deadlines: {critical: 7, high: 14, medium: 30}
---

# config Audit Profile

Portable Audit Pro profile bundled with the Hermes skill install.
