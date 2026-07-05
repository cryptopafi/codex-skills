# Source Hierarchy

Use this hierarchy for RUO Peptides financial-audit facts.

## Source Ranks

1. Direct Pafi correction or explicit owner decision.
2. Primary evidence: blockchain, bank/Zen proof, Telegram/WhatsApp source messages, screenshots, physical stock counts, Janoshik/COA account proof.
3. PepInternal for current stock, expenses, and account data only where Pafi declared PepInternal canonical.
4. Airtable as interim working audit layer.
5. Google Sheets as historical/scratch source unless not superseded.
6. Derived summaries, PDFs, project cards, and handoff notes as outputs only.

## Conflict Rules

- Use the highest-ranked complete source.
- If a direct Pafi correction conflicts with a sheet, the correction wins and the sheet becomes superseded evidence.
- If PepInternal dates conflict with Telegram/WhatsApp source chronology, prefer the source chronology when Pafi has said PepInternal dates were data-entry dates.
- If an output artifact conflicts with the evidence register, treat the output as stale.
- If two primary evidence sources conflict, preserve both, state the residual, and open an exception.

## Required Source Fields

For each material fact, capture:

- source name or artifact
- source rank
- source date
- transaction/evidence date
- confidence: `high`, `medium`, or `low`
- supersedes: old figure or `none`
- unresolved fields

## Confidence Guidance

- `high`: owner correction or direct source proof with balanced arithmetic.
- `medium`: strong source but missing date, FX, or custody detail.
- `low`: screenshot/cropped note/derived summary without direct proof.
