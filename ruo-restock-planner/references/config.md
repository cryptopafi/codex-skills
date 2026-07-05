# RUO Restock Planner Configuration

Default values are intentionally conservative and should be overridden when Pafi gives better operating numbers. Council-adjusted v1 (2026-07-02): lead time is a single conservative number, not a fitted distribution; safety stock is coverage-based, not statistical, until there are enough restocks. Shelf life for lyophilized peptides is 2 years.

```json
{
  "review_days": 7,
  "safety_cover_days": 14,
  "min_stock_floor": 5,
  "supplier_quoted_lead_days": null,
  "coa_readiness_lag_days": 7,
  "lead_time_hard_floor_days": 31,
  "high_velocity_threshold_weekly_units": 8,
  "high_velocity_multiplier": 1.25,
  "launch_multiplier": 1.5,
  "coa_fixed_usd_per_sku": null,
  "coa_cap_fraction": 0.10,
  "shelf_life_days": 730,
  "shelf_usage_cap": 0.8,
  "supplier_moq": null,
  "fx_usd_eur": null,
  "round_to_pack_size": 1,
  "plan_zero_demand": false,
  "stack_scenario": null,
  "log_file": null
}
```

Lead-time notes:

- Measured restock receipt lead time (paid -> received) as of 2026-07-02: `[5, 5, 5, 13]` days (n=4) plus one open restock stuck 31+ days. `sigma` from 4 points is noise, so do not model a distribution.
- `planning_lead_days = max(observed_receipt_lt + coa_readiness_lag_days, supplier_quoted_lead_days, lead_time_hard_floor_days)`.
- `received_date` is physical receipt, not sellable-ready; `coa_readiness_lag_days` covers COA/testing and is currently a conservative estimate (flag `SS_HEURISTIC`). Log a `ready_date` on restocks to measure it.
- Always stamp the restock sample size (n) the lead time was derived from.

Economic batch / shelf life:

- `MOQ_QA_floor = ceil(coa_fixed_usd_per_sku / (coa_cap_fraction * unit_gross_margin_eur))`.
- `shelf_life_cap = floor(forecast_daily * shelf_life_days * shelf_usage_cap)` with `shelf_life_days = 730` (2-year lyophilized). At this shelf life the cap rarely binds for fast movers; it mainly flags slow SKUs whose COA batch floor exceeds two years of demand as `COA_UNECONOMIC`.

Demand reason codes (only `SALE` feeds the forecast):

- `SALE` (real paid customer order)
- `TRANSFER` (staff transfer, personal/internal account, stock transfer)
- `SAMPLE` (sample / personal-internal sample)
- `GIFT` (cadou / gratis / gift, whole order or free BAC/apa)
- `LOSS` (lost / damaged)
- `RETURN` (retour / return)
- `SUBSTITUTION` (supplier cancelled / replaced / substitution / short delivery)
- `TEST_CONSUMED` (vials consumed for COA/testing; also deducts usable received qty)

Stack tag: if `orders`/`order_items` carry a `stack_tag`/`protocol_id`, record standalone-vs-in-stack per component so future stack demand is measurable without double-counting Layer 1.

Default recommendation labels:

- `ORDER_NOW`: available pipeline stock is at or below reorder point (s) and no transfer covers it.
- `TRANSFER_FIRST`: another location has surplus above its own reorder point that covers the shortfall.
- `WATCH`: no immediate order, but target coverage is below 45 days.
- `OK`: enough coverage for lead time and safety stock.
- `DISCOVERY_CANDIDATE`: SKU is out of stock (`current_stock<=0 AND incoming<=0`) so demand is unobservable. Bypasses reorder/economic/shelf-life math; routed to `discovery_review` with a small capped probe qty (`discovery_cap` default 10) and a human "not intentionally discontinued?" gate. Never auto-order.
- `COA_UNECONOMIC`: COA batch floor exceeds what sells within shelf life; do not auto-order. (Never applied to a censored/out-of-stock SKU.)
- `ASSUMPTION_DRIVEN`: figure comes from a human-supplied stack scenario, not measured demand.
- `DATA_GAP`: missing core cost/stock/demand/margin/shelf-life data.
- `NO_DEMAND`: no recent customer demand and no stock; do not auto-order unless seeding a new SKU.

Owner inputs to capture once (see skill Owner Inputs): per top-mover, stockout cost vs expiry write-off; supplier quoted lead time.
