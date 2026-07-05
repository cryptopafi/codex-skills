# Audit Model

Use this model for RUO Peptides audit propagation.

## Currency Rules

- Procurement, supplier payments, COA/testing, Vic capital, and cost basis are USD-native unless transaction proof says otherwise.
- Customer sales and Dragoș cash targets are EUR-primary unless transaction proof says otherwise.
- Use the active audit FX rate only when required. State the rate and whether the amount is native or converted.
- Do not mix USD and EUR in a total without showing conversion.

## Ledger Objects

- Evidence register: source facts and corrections.
- Transaction/order ledger: customer orders, supplier orders, internal orders, stock transfers.
- Cash ledger: bank, crypto, Zen, cash, processor, custodian.
- Treasury: cash that should exist after cash-in/cash-out and separated treasuries.
- Customer account: advances, delivered value, remaining credit/liability.
- Participant account: internal consumption at cost, paid amounts, owed/credit.
- Inventory: Bucharest, Ibiza, on-order, delivered, lost, broken, personal use.
- Owner investment: Vic/Pafi/other owner-funded costs, capital returns, offsets.
- Cost basis/P&L: fully-loaded SKU cost, COA allocation, double-counting flags.
- Outputs: project card, Markdown reports, PDFs, Airtable, PepInternal notes, handoffs.

## Core Invariants

Cash:

```text
cash_in - cash_out - separated_treasury = residual
```

Customer credit:

```text
advance_received - delivered_discounted_value = remaining_credit_or_liability
```

Participant balance:

```text
consumption_at_cost - paid = owed_or_credit
```

Stock:

```text
opening + received - sales - internal_use - losses = closing
```

Owner investment:

```text
owner_funded_costs - returns - personal_consumption_offsets = net_owner_receivable
```

COA/batch:

```text
batch_cost = acquisition + transport + label + allocated_COA_and_testing + allocated_testing_logistics
```

## Blocking Conditions

Return `BLOCKED` if:

- source authority cannot be determined for a core figure
- a cash correction cannot be propagated to treasury
- a delivered sale/internal order has unknown stock impact
- a customer advance correction has no delivered-value calculation
- an owner investment correction has no capital-return/offset treatment
- a published key number changes but stale-output scan is not possible
