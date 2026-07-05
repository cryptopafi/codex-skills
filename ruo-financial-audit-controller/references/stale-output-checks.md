# Stale Output Checks

Run these checks before finalizing a correction that changes a key number or source treatment.

## Key Numbers

Treat these as key numbers:

- treasury total
- Dragoș cash target
- Dragoș total accountable
- Ehsan credit/liability
- Pafi/Vic/Dragoș/Narcis participant balances
- Vic investment and net receivable
- Bucharest/Ibiza stock totals
- supplier order totals, shipping deltas, and payment totals
- COA/Janoshik cost totals and batch allocations
- customer receivables and delivered/undelivered balances

## Required Scan Surfaces

When a key number changes, scan or update:

- current answer
- current project card or project summary
- current session handoff
- local Markdown audit reports
- PDF source files or regenerated PDF outputs when in scope
- Airtable/PepInternal notes when they are the working record
- Cortex/wiki handoff if the change is significant

## Supersession Language

Use explicit language:

- `superseded by <new source/date>`
- `historical audit trail only`
- `old model retained for explanation, not live figures`
- `dashboard match superseded unless offset documented`

## Completion Rule

Do not return `PASS` if an old key number remains in a live output without a superseded/historical label.
