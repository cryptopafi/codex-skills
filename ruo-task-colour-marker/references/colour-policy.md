# RUO Dashboard Colour Policy

## Green

Use `green` when a task is verified complete, explicitly decided by Pafi, or safe to proceed with no known blocker. Examples:

- Pafi says "already decided" and the decision boundary is recorded.
- Supabase and website evidence both satisfy the acceptance criteria.
- Required proof, owner, and next action are all present and the task is marked done.

## Yellow

Use `yellow` when the task is active but incomplete, partly verified, delegated, waiting for proof, or ready for owner review. Examples:

- Supabase is correct but website metadata still needs fixing.
- Owner is assigned but proof is not saved yet.
- Compliance wording exists as a draft but Vic has not signed off.

## Red

Use `red` when the task is blocked or proceeding would create business, compliance, data, or customer-facing risk. Examples:

- Legal/counsel approval is required before public changes.
- A product page contains conflicting active data.
- Money, stock, QR, COA, or transaction proof is missing for a critical decision.

## Grey

Use `grey` when the task is parked, planned, superseded, inactive, or not yet meant for execution. Examples:

- A task has been transformed into a different parent lane.
- A future-phase item is tracked but not active.
- A previous task remains only as historical context.

## Required Evidence Wording

Good reasons are specific:

- "Pafi marked decided on 2026-06-30; Narcis manages workflow."
- "DB verified 5 mg, website OG/Twitter metadata still has 10mg."
- "Waiting for Vic compliance signoff before public activation."

Weak reasons are not enough:

- "Seems ok."
- "Probably done."
- "Need to check."
