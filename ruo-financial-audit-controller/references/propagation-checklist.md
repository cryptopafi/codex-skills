# Propagation Checklist

Use this checklist for every RUO audit correction or transaction update.

## Control Matrix Status Values

- `updated`: the ledger/surface was changed or the answer states the exact new treatment.
- `not_applicable`: the ledger/surface is genuinely unaffected; include a short reason.
- `blocked`: required impact cannot be determined; include owner/question.

## Mandatory Rows

1. Evidence register.
2. Transaction/order ledger.
3. Cash/crypto/bank/Zen.
4. Treasury/custodian target.
5. Customer credit/liability.
6. Receivable/payable.
7. Participant/internal account.
8. Inventory movement/location.
9. Owner investment/capital return.
10. Cost basis/P&L/COA allocation.
11. Exceptions/questions.
12. Published outputs.

## Common Propagation Patterns

### Customer Advance Correction

Affected rows normally include evidence, cash, treasury, customer credit/liability, exceptions, and published outputs. Inventory is affected only if delivered order scope changes.

### Delivered Customer Order

Affected rows normally include transaction ledger, customer account, cash/payment status, inventory location, receivable if unpaid, and published outputs.

### Internal Consumption

Affected rows normally include participant account, inventory, cost basis, receivable/payable, and owner offsets when the person is also an investor.

### Supplier Order

Affected rows normally include supplier transaction ledger, cash/crypto/Zen, stock on-order or received, transport allocation, inventory, and owner investment if owner-funded.

### COA / Janoshik Cost

Affected rows normally include expense, cash, batch cost allocation, cost basis/P&L, inventory batch, and stale cost summaries. Testing logistics must be allocated to the specific tested batch unless explicitly excluded.

### Published Output Update

Affected rows normally include stale-output scan, project card, handoff, local reports, PDF sources, and any generated PDF/HTML artifacts.

## Refusal Rules

- Do not claim a correction is complete if any mandatory row is omitted.
- Do not hide a `blocked` row in prose.
- Do not use `not_applicable` for stock or cash without a reason.
- Do not carry old figures forward without a `superseded` label.
