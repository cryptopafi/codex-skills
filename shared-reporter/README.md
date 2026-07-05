# Shared Reporter — Usage Guide

## Quick Start

Any NexusOS agent can generate HTML reports by invoking this shared skill.

### 1. Create a `publish-report` wrapper in your agent's skills directory

```
~/.nexus/v2/agents/{agent}/skills/publish-report/SKILL.md
# or
~/.claude/plugins/{plugin}/skills/publish-report/SKILL.md
```

### 2. From your wrapper, invoke the shared reporter

```
Agent tool:
  prompt: "You are the shared-reporter. Read SKILL.md at ~/.nexus/v2/shared-skills/reporter/SKILL.md. Generate a report from: {ReporterInput JSON}"
  model: sonnet
```

### 3. ReporterInput Schema

```json
{
  "task": "publish",
  "report_type": "research | marketing | health | travel | finance | ops | session",
  "report_markdown": "# Your Report Content...",
  "metadata": {
    "title": "Report Title",
    "agent": "your-agent-name",
    "date": "2026-03-28"
  },
  "context": {
    "any_key": "any_value"
  },
  "tier": 2,
  "deploy_vps": true
}
```

### 4. ReporterOutput Schema

```json
{
  "agent": "shared-reporter",
  "status": "published | local_only | error",
  "result": {
    "files": { "html": "/path/to/report.html" },
    "vps_url": "http://89.116.229.189/nexus/{slug}.html",
    "share_url": "http://89.116.229.189/nexus/{slug}.html"
  },
  "metadata": {
    "tier": 2,
    "report_type": "research",
    "deployed_to_vps": true,
    "calling_agent": "delphi"
  }
}
```

## Report Types and Context Fields

| report_type | Key context fields |
|:---|:---|
| research | epr_score, depth, source_count, duration_seconds |
| marketing | campaign_id, overall_score, metrics, roi |
| health | biomarkers_flagged, biomarkers_total, risk_level |
| travel | trip_dates, destinations, budget, booking_status |
| finance | portfolio_value, period, expense_categories |
| ops | incident_count, uptime_pct, cost_total |
| session | tasks_completed, next_steps |

## Design System

See SKILL.md for full design tokens. Key values:
- Dark bg: #0A0A0F / Card: #111118 / Accent: #58a6ff
- Fonts: Inter (body) + JetBrains Mono (code)
- Agent accent overrides available (orange for Mercury, green for Health, etc.)

## VPS Config

Centralized at `~/.nexus/config/vps.yaml`. Reporter reads this at runtime. Do NOT hardcode VPS paths.
