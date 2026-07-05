#!/usr/bin/env python3
"""RUO read-only restock planner — stockout-censored demand v1.4.5.

The script accepts either a snapshot JSON or fetches a live read-only snapshot from
Supabase using environment variables. It never writes to Supabase.

v1.4.0 additions:
  --sku-config <path>   : per-SKU tier, COA cost, personal_fraction, stack floors, budget cap
  --budget-cap-usd      : trim growth-driven order excess to fit budget ceiling
  Per-SKU COA cost replaces single flat coa; market-priority tier floors replace flat min_stock_floor.
  Joint stack floors: if any component needs restock, all stack members get lifted tier_floor.
  Personal-use split is advisory only (does not change reorder qty).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Any


WHOLE_ORDER_EXCLUDE_RE = re.compile(
    r"(staff[_ -]?transfer|personal/internal|personal account|no customer sale|"
    r"no cash movement|internal owner account|team internal|stock transfer|"
    r"retour|return)",
    re.I,
)
GIFT_TEXT_RE = re.compile(r"(cadou|gratis|gift|sample|coa test|free\s+bac|apa\s+gratis)", re.I)
BAC_RE = re.compile(r"(bac|water|apa)", re.I)


def parse_date(value: Any) -> dt.datetime | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = dt.datetime.fromisoformat(text + "T00:00:00+00:00")
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def number(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def ceil_to_pack(qty: float, pack_size: int) -> int:
    pack = max(1, int(pack_size or 1))
    return int(math.ceil(max(0.0, qty) / pack) * pack)


def supabase_get(base_url: str, key: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
    url = base_url.rstrip("/") + "/rest/v1/" + path
    if params:
        url += "?" + urllib.parse.urlencode(params, safe="*,.()")
    request = urllib.request.Request(
        url,
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_live_snapshot() -> dict[str, Any]:
    base_url = os.environ.get("RUO_SUPABASE_URL")
    key = os.environ.get("RUO_SUPABASE_SERVICE_ROLE_KEY")
    if not base_url or not key:
        raise SystemExit("live mode requires RUO_SUPABASE_URL and RUO_SUPABASE_SERVICE_ROLE_KEY env vars")
    return {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "skus": supabase_get(
            base_url,
            key,
            "skus",
            {"select": "id,code,name,is_active,stock_qty,cost_total_usd,cost_coa_usd,sell_eur,category"},
        ),
        "stock_by_location": supabase_get(
            base_url,
            key,
            "v_stock_by_location",
            {"select": "sku_id,code,name,location,qty"},
        ),
        "orders": supabase_get(
            base_url,
            key,
            "orders",
            {"select": "id,order_date,status,payment_status,source,reference,notes,created_at,total_eur"},
        ),
        "order_items": supabase_get(
            base_url,
            key,
            "order_items",
            {"select": "id,order_id,sku_id,qty,line_total_eur,unit_price_eur,title,variant_title,external_sku"},
        ),
        "restocks": supabase_get(
            base_url,
            key,
            "restocks",
            {"select": "id,order_date,received_date,status,notes,paid_date"},
        ),
        "restock_items": supabase_get(
            base_url,
            key,
            "restock_items",
            {"select": "id,restock_id,sku_id,qty,unit_price_usd,line_total_usd"},
        ),
    }


def load_snapshot(args: argparse.Namespace) -> dict[str, Any]:
    if args.live:
        return fetch_live_snapshot()
    if args.input:
        with open(args.input, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return json.load(sys.stdin)


def load_sku_config(path: str | None) -> dict[str, Any]:
    """Load and return sku-config JSON. Returns empty dict if path is None."""
    if path is None:
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_sku_config(cfg: dict[str, Any], snapshot_codes: set[str]) -> list[str]:
    """Return config_warnings for codes in config not found in snapshot."""
    warnings: list[str] = []
    if not cfg:
        return warnings
    for code in cfg.get("skus", {}):
        if code not in snapshot_codes:
            warnings.append(f"CONFIG_SKU_NOT_IN_SNAPSHOT: {code}")
    for stack_name, members in cfg.get("stacks", {}).items():
        for code in members:
            if code not in snapshot_codes:
                warnings.append(f"CONFIG_STACK_COMPONENT_NOT_IN_SNAPSHOT: {stack_name}/{code}")
    return warnings


def order_reserves_stock(order: dict[str, Any]) -> bool:
    """v1.4.2: a paid-but-undelivered order that will ship physical vials reserves stock.
    Counts ALL real outflow (customer, personal/internal, gifts) — because any of them
    deplete inventory. Excludes delivered, cancelled/refunded, and credit notes."""
    st = str(order.get("status") or "").lower()
    if st in {"delivered", "cancelled", "canceled", "deleted", "refunded"}:
        return False
    notes = str(order.get("notes") or "").lower()
    if "credit note" in notes or "customer_credit" in notes:
        return False
    return True


def order_is_customer_demand(order: dict[str, Any]) -> bool:
    status = str(order.get("status") or "").lower()
    if status in {"cancelled", "canceled", "deleted", "refunded"}:
        return False
    text = " ".join(
        str(order.get(field) or "")
        for field in ("source", "reference", "notes", "payment_status")
    )
    if WHOLE_ORDER_EXCLUDE_RE.search(text):
        return False
    if GIFT_TEXT_RE.search(text) and number(order.get("total_eur")) <= 0:
        return False
    return True


def item_is_customer_demand(item: dict[str, Any], order: dict[str, Any], sku: dict[str, Any]) -> bool:
    text = " ".join(
        str(value or "")
        for value in (
            order.get("notes"),
            item.get("title"),
            item.get("variant_title"),
            item.get("external_sku"),
            sku.get("code"),
            sku.get("name"),
        )
    )
    if GIFT_TEXT_RE.search(text):
        if number(item.get("line_total_eur")) <= 0 or number(item.get("unit_price_eur")) <= 0:
            return False
        if BAC_RE.search(str(sku.get("code") or "")) or BAC_RE.search(str(sku.get("name") or "")):
            return False
    return True


def restock_is_incoming(restock: dict[str, Any]) -> bool:
    status = str(restock.get("status") or "").lower()
    if status in {"received", "cancelled", "canceled", "deleted", "closed"}:
        return False
    if restock.get("received_date"):
        return False
    return True


def measure_receipt_lead_times(restocks: list[dict[str, Any]]) -> tuple[float | None, int]:
    """Return (max_observed_days, sample_n) from restocks that have both paid/order date and received_date."""
    lead_times: list[float] = []
    for restock in restocks:
        received = parse_date(restock.get("received_date"))
        if not received:
            continue
        paid = parse_date(restock.get("paid_date") or restock.get("order_date"))
        if not paid:
            continue
        days = (received - paid).total_seconds() / 86400.0
        if days >= 0:
            lead_times.append(days)
    if lead_times:
        return max(lead_times), len(lead_times)
    return None, 0


def load_stack_scenario(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("stacks", [])


def _recompute_reorder(
    forecast_daily: float,
    applied_floor: int,
    planning_lead_days: float,
    review_days: int,
    safety_cover_days: int,
    pack_size: int,
    pipeline: float,
    transfer_qty: int,
) -> tuple[int, int, int, int]:
    """Return (minimum_stock, reorder_point, target_stock, final_order_qty_raw_po_shortfall)."""
    minimum_stock = max(applied_floor, math.ceil(forecast_daily * safety_cover_days))
    reorder_point = math.ceil(forecast_daily * (planning_lead_days + review_days) + minimum_stock)
    target_stock = math.ceil(forecast_daily * (planning_lead_days + review_days + safety_cover_days) + minimum_stock)
    raw_order_qty = max(0.0, target_stock - pipeline)
    recommended_order_qty = ceil_to_pack(raw_order_qty, pack_size)
    po_shortfall = max(0, recommended_order_qty - transfer_qty)
    return minimum_stock, reorder_point, target_stock, po_shortfall


def build_report(snapshot: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    now = parse_date(args.as_of) or dt.datetime.now(dt.timezone.utc)

    # --- v1.4.0: Load SKU config ---
    cfg = load_sku_config(args.sku_config)
    cfg_skus = cfg.get("skus", {})
    cfg_stacks = cfg.get("stacks", {})  # {stack_name: [code, ...]}
    cfg_tier_floors: dict[str, int] = {k: int(v) for k, v in cfg.get("tier_floors", {}).items()} if cfg else {}
    cfg_unproven_floor_cap: int = int(cfg.get("unproven_floor_cap", 3)) if cfg else 3
    cfg_unproven_velocity_threshold: float = float(cfg.get("unproven_velocity_threshold_90d", 1)) if cfg else 1.0
    cfg_default_personal_fraction: float = float(cfg.get("default_personal_fraction", 0.5)) if cfg else 0.5
    cfg_budget_cap: float | None = cfg.get("budget_cap_usd") if cfg else None
    # Config supplier_moq overrides default, but CLI --supplier-moq overrides config
    cfg_supplier_moq: float | None = float(cfg.get("supplier_moq")) if cfg and cfg.get("supplier_moq") is not None else None
    cfg_coa_group_rate: float = float(cfg.get("coa_group_rate", 1.0)) if cfg else 1.0

    # Default tier floors if not in config
    default_tier_floors = {"HIGH": 8, "MED": 4, "LOW": 2}
    effective_tier_floors = {**default_tier_floors, **cfg_tier_floors}

    # --- Lead time ---
    observed_receipt_lt, lead_time_sample_n = measure_receipt_lead_times(snapshot.get("restocks", []))
    # config overrides CLI defaults for lead-time params (config = operating source of truth)
    coa_readiness_lag = cfg.get("coa_readiness_lag_days") if (cfg and cfg.get("coa_readiness_lag_days") is not None) else args.coa_readiness_lag_days
    hard_floor = cfg.get("lead_time_hard_floor_days") if (cfg and cfg.get("lead_time_hard_floor_days") is not None) else args.lead_time_hard_floor_days
    supplier_quoted = args.supplier_quoted_lead_days if args.supplier_quoted_lead_days is not None else (cfg.get("supplier_quoted_lead_days") if cfg else None)

    # Supplier lead (order->received) + COA readiness = ready-to-sell. Supabase received_date is a
    # log-date not physical arrival, so the measured receipt LT is unreliable; the supplier-quoted
    # number governs planning.
    if observed_receipt_lt is not None or supplier_quoted is not None:
        planning_lead_days = max(
            (observed_receipt_lt or 0.0) + coa_readiness_lag,
            (supplier_quoted + coa_readiness_lag) if supplier_quoted else 0.0,
            hard_floor,
        )
    else:
        planning_lead_days = max(args.lead_days, hard_floor)

    safety_cover_days = cfg.get("safety_cover_days") if (cfg and cfg.get("safety_cover_days") is not None) else args.safety_cover_days

    # --- Effective supplier_moq: CLI > config > None ---
    supplier_moq: float | None = args.supplier_moq if args.supplier_moq is not None else cfg_supplier_moq

    # --- Budget cap: CLI > config ---
    budget_cap_usd: float | None = args.budget_cap_usd if args.budget_cap_usd is not None else cfg_budget_cap

    # --- Stack scenario (legacy --stack-scenario-file) ---
    stack_by_sku: dict[str, dict[str, Any]] = defaultdict(lambda: {"assumption_driven_daily": 0.0, "per_stack": []})
    if args.stack_scenario_file:
        stacks = load_stack_scenario(args.stack_scenario_file)
        for stack in stacks:
            sid = stack.get("stack_id", "")
            uptake = number(stack.get("expected_stack_uptake_daily"))
            for sku_code, bom_qty in (stack.get("components") or {}).items():
                contrib = uptake * number(bom_qty)
                stack_by_sku[sku_code]["assumption_driven_daily"] += contrib
                stack_by_sku[sku_code]["per_stack"].append({
                    "stack_id": sid,
                    "expected_stack_uptake_daily": uptake,
                    "bom_qty": number(bom_qty),
                    "contribution_daily": round(contrib, 4),
                })
                stack_by_sku[sku_code]["flag"] = "ASSUMPTION_DRIVEN"

    sku_by_id = {sku["id"]: sku for sku in snapshot.get("skus", [])}
    sku_by_code = {sku.get("code"): sku for sku in snapshot.get("skus", []) if sku.get("code")}
    snapshot_codes: set[str] = set(sku_by_code.keys())

    # --- v1.4.0: Validate config codes ---
    config_warnings: list[str] = validate_sku_config(cfg, snapshot_codes)

    stock_by_sku: dict[str, float] = defaultdict(float)
    stock_locations: dict[str, dict[str, float]] = defaultdict(dict)
    for row in snapshot.get("stock_by_location", []):
        qty = number(row.get("qty"))
        sku_id = row.get("sku_id")
        if not sku_id:
            continue
        stock_by_sku[sku_id] += qty
        stock_locations[sku_id][str(row.get("location") or "unknown")] = qty

    order_by_id = {order["id"]: order for order in snapshot.get("orders", [])}
    demand_windows: dict[str, dict[str, float]] = defaultdict(lambda: {"30d": 0.0, "90d": 0.0})
    # Track earliest order date per SKU for days_observed
    earliest_order_date: dict[str, dt.datetime] = {}
    trigger_demand: dict[str, float] = defaultdict(float)
    excluded_order_items = 0
    included_order_items = 0
    committed_by_sku: dict[str, float] = defaultdict(float)  # v1.4.2: paid-not-delivered reservation
    for item in snapshot.get("order_items", []):
        order = order_by_id.get(item.get("order_id"))
        if not order or not order_is_customer_demand(order):
            excluded_order_items += 1
            continue
        order_date = parse_date(order.get("order_date") or order.get("created_at"))
        if not order_date:
            excluded_order_items += 1
            continue
        sku_id = item.get("sku_id")
        sku = sku_by_id.get(sku_id)
        if not sku:
            excluded_order_items += 1
            continue
        if not item_is_customer_demand(item, order, sku):
            excluded_order_items += 1
            continue
        qty = number(item.get("qty"))
        age_days = (now - order_date).days
        if 0 <= age_days <= 90:
            demand_windows[sku_id]["90d"] += qty
            if sku_id not in earliest_order_date or order_date < earliest_order_date[sku_id]:
                earliest_order_date[sku_id] = order_date
        if 0 <= age_days <= 30:
            demand_windows[sku_id]["30d"] += qty
        if args.trigger_order_id and item.get("order_id") == args.trigger_order_id:
            trigger_demand[sku_id] += qty
        included_order_items += 1

    restock_by_id = {restock["id"]: restock for restock in snapshot.get("restocks", [])}
    incoming_by_sku: dict[str, float] = defaultdict(float)
    open_restock_rows = 0
    restock_item_count_by_restock: dict[str, int] = defaultdict(int)
    for item in snapshot.get("restock_items", []):
        restock_item_count_by_restock[str(item.get("restock_id"))] += 1
    open_restocks_without_items = [
        {
            "restock_id": restock.get("id"),
            "order_date": restock.get("order_date"),
            "status": restock.get("status"),
            "notes": restock.get("notes"),
        }
        for restock in snapshot.get("restocks", [])
        if restock_is_incoming(restock) and restock_item_count_by_restock[str(restock.get("id"))] == 0
    ]
    for item in snapshot.get("restock_items", []):
        restock = restock_by_id.get(item.get("restock_id"))
        if not restock or not restock_is_incoming(restock):
            continue
        sku_id = item.get("sku_id")
        if sku_id in sku_by_id:
            incoming_by_sku[sku_id] += number(item.get("qty"))
            open_restock_rows += 1

    # v1.4.2: committed reservation — paid-but-undelivered outflow (customer + personal + gifts)
    for item in snapshot.get("order_items", []):
        order = order_by_id.get(item.get("order_id"))
        if not order or not order_reserves_stock(order):
            continue
        sku_id = item.get("sku_id")
        if sku_id in sku_by_id:
            committed_by_sku[sku_id] += number(item.get("qty"))

    recommendations = []
    excluded_skus = []
    discovery_review: list[dict[str, Any]] = []
    pack_size = max(1, int(cfg.get("round_to_pack_size") or args.round_to_pack_size or 1))  # box size (10 vials/box)
    min_stock_floor = args.min_stock_floor
    review_days = args.review_days

    # Economic batch params
    coa_cap_fraction = args.coa_cap_fraction
    shelf_life_days = args.shelf_life_days
    shelf_usage_cap = args.shelf_usage_cap
    coa_fixed_per_sku = args.coa_fixed_usd_per_sku

    # v1.3.0 discovery params
    discovery_cap: int = args.discovery_cap
    discovery_qty_override: int | None = args.discovery_qty

    log_records: list[dict[str, Any]] = []
    state_log_records: list[dict[str, Any]] = []

    for sku_id, sku in sku_by_id.items():
        if not args.include_inactive and sku.get("is_active") is False:
            excluded_skus.append({"sku_id": sku_id, "code": sku.get("code"), "reason": "inactive_or_suspended"})
            continue

        windows = demand_windows[sku_id]
        sku_code = sku.get("code") or ""

        # --- v1.4.0: Per-SKU config lookups ---
        sku_cfg = cfg_skus.get(sku_code, {})
        tier: str = sku_cfg.get("tier", "LOW")
        tier_floor: int = effective_tier_floors.get(tier, 2)
        personal_fraction: float = float(sku_cfg.get("personal_fraction", cfg_default_personal_fraction))

        # Per-SKU COA cost
        effective_coa_usd: float | None = None
        if "coa_cost_usd" in sku_cfg:
            effective_coa_usd = float(sku_cfg["coa_cost_usd"]) * cfg_coa_group_rate
        elif coa_fixed_per_sku is not None:
            effective_coa_usd = coa_fixed_per_sku

        # --- Demand ---
        d30 = windows["30d"] / 30.0
        span_of_history = (
            (now - earliest_order_date[sku_id]).days
            if sku_id in earliest_order_date
            else 0
        )
        days_observed = max(1, min(span_of_history, 90))
        all_data_avg = windows["90d"] / days_observed
        base_daily = max(d30, all_data_avg)

        multiplier = args.demand_multiplier
        if base_daily * 7.0 >= args.high_velocity_threshold_weekly_units:
            multiplier = max(multiplier, args.high_velocity_multiplier)
        forecast_daily = base_daily * multiplier

        # --- v1.4.0: Market-priority tier floors (FLOOR-AS-FLOOR, never cap) ---
        velocity_90d = windows["90d"]
        is_unproven = velocity_90d <= cfg_unproven_velocity_threshold
        if is_unproven:
            applied_floor = min(tier_floor, cfg_unproven_floor_cap)
        else:
            applied_floor = tier_floor

        # minimum_stock = max(applied_floor, ceil(forecast_daily * safety_cover_days))
        # This means velocity-driven need always wins if > applied_floor
        minimum_stock = max(applied_floor, math.ceil(forecast_daily * safety_cover_days))
        reorder_point = math.ceil(forecast_daily * (planning_lead_days + review_days) + minimum_stock)
        target_stock = math.ceil(forecast_daily * (planning_lead_days + review_days + safety_cover_days) + minimum_stock)

        current_stock = stock_by_sku.get(sku_id, number(sku.get("stock_qty")))
        incoming = incoming_by_sku.get(sku_id, 0.0)
        # v1.4.4: Supabase stock already decrements when an order is placed (paid), NOT on delivery.
        # So current_stock is ALREADY net of undelivered orders = available-to-sell. Do NOT subtract
        # committed again (that double-counts). committed_reserved is kept as info only.
        committed_reserved = committed_by_sku.get(sku_id, 0.0)  # info: sold-but-not-shipped (already out of stock number)
        available_stock = current_stock
        pipeline = current_stock + incoming

        # --- v1.3.0: THREE-STATE DEMAND LABEL ---
        if current_stock <= 0 and incoming <= 0:
            demand_state = "DEMAND_UNKNOWN_CENSORED"
        elif current_stock > 0 and windows["90d"] <= 0:
            demand_state = "DEMAND_KNOWN_LOW"
        else:
            demand_state = "DEMAND_KNOWN"

        censored_with_signal: bool = (demand_state == "DEMAND_UNKNOWN_CENSORED" and windows["90d"] > 0)

        # --- Stock-state log accumulation (v1.3.0) ---
        state_log_records.append({
            "date": now.date().isoformat(),
            "sku_id": sku_id,
            "code": sku_code,
            "current_stock": current_stock,
            "incoming": incoming,
        })

        # --- DISCOVERY path: censored SKUs bypass normal reorder machinery ---
        if demand_state == "DEMAND_UNKNOWN_CENSORED":
            warnings: list[str] = []
            if number(sku.get("cost_total_usd")) <= 0:
                warnings.append("MISSING_COST_TOTAL_USD")
            warnings.append("FORECAST_IS_LOWER_BOUND")
            warnings.append("SS_HEURISTIC")
            # v1.4.0: unproven cap applies in discovery path too
            disc_applied_floor = min(tier_floor, cfg_unproven_floor_cap) if is_unproven else tier_floor
            if personal_fraction >= 0.5:
                warnings.append("PERSONAL_USE_SKEW")

            # Compute discovery_qty (capped, bypasses economics entirely)
            if discovery_qty_override is not None:
                raw_disc_qty = min(discovery_qty_override, discovery_cap)
            else:
                raw_disc_qty = min(max(disc_applied_floor, pack_size), discovery_cap)
            computed_discovery_qty = raw_disc_qty

            status = "PARKED"
            warnings.append("PARKED_OUT_OF_STOCK")
            final_order_qty = 0  # parked: no order until stock is received

            cost_total_usd = number(sku.get("cost_total_usd"))
            db_coa_usd = number(sku.get("cost_coa_usd"))

            locs = stock_locations.get(sku_id, {})

            stack_assumption: dict[str, Any] | None = None
            if args.stack_scenario_file and sku_code and sku_code in stack_by_sku:
                sa = stack_by_sku[sku_code]
                stack_assumption = {
                    "assumption_driven_daily": round(sa["assumption_driven_daily"], 4),
                    "per_stack": sa["per_stack"],
                    "flag": sa.get("flag", "ASSUMPTION_DRIVEN"),
                }

            # v1.4.0 advisory fields
            replenishment_velocity = round(forecast_daily, 4)
            market_velocity = round(forecast_daily * (1.0 - personal_fraction), 4)

            recommendations.append({
                "sku_id": sku_id,
                "code": sku_code,
                "name": sku.get("name"),
                "is_active": sku.get("is_active"),
                "status": status,
                "demand_state": demand_state,
                "censored_with_signal": censored_with_signal,
                "recommended_order_qty": 0,
                "reorder_volume": 0,
                "final_order_qty": 0,
                "order_boxes": 0,
                "binding_constraint": "censored",
                "planning_lead_days": round(planning_lead_days, 1),
                "lead_time_sample_n": lead_time_sample_n,
                "days_of_supply": None,
                "current_stock": current_stock,
                "stock_by_location": locs,
                "incoming_open_qty": incoming,
                "pipeline_stock": pipeline,
                "committed_reserved_qty": committed_reserved,
                "available_stock": available_stock,
                "customer_demand_30d": windows["30d"],
                "customer_demand_90d": windows["90d"],
                "days_observed": days_observed,
                "forecast_daily_demand": replenishment_velocity,
                "forecast_weekly_demand": round(forecast_daily * 7.0, 2),
                "replenishment_velocity": replenishment_velocity,
                "market_velocity": market_velocity,
                "personal_fraction": personal_fraction,
                "market_priority_tier": tier,
                "growth_priority": tier,
                "applied_floor": disc_applied_floor,
                "minimum_stock": minimum_stock,
                "reorder_point": reorder_point,
                "target_stock": target_stock,
                "cost_total_usd": cost_total_usd,
                "cost_coa_usd_from_db": db_coa_usd,
                "effective_coa_usd": round(effective_coa_usd, 2) if effective_coa_usd is not None else None,
                "fixed_coa_per_vial_usd": 0.0,
                "loaded_cost_usd_for_new_order": cost_total_usd,
                "sell_eur": sku.get("sell_eur"),
                "margin_eur_after_coa": None,
                "economic_batch_detail": {
                    "moq_qa_floor": None,
                    "shelf_life_cap": None,
                    "economic_batch": None,
                    "coa_per_vial_usd": None,
                },
                "transfer_recommendation": None,
                "stack_assumption": stack_assumption,
                "stack_floor_applied": None,
                "warnings": warnings,
            })

            discovery_review.append({
                "sku_id": sku_id,
                "code": sku_code,
                "name": sku.get("name"),
                "incoming_open_qty": incoming,
                "restock_scheduled": incoming > 0,
                "prior_90d_sales": windows["90d"],
                "note": (
                    f"Parked (out of stock). Restock incoming in an open PO: {int(incoming)} unit(s)."
                    if incoming > 0 else
                    "Parked (out of stock). No restock scheduled — un-parks automatically when stock is received."
                ),
            })

            log_records.append({
                "date": now.date().isoformat(),
                "sku_id": sku_id,
                "code": sku_code,
                "recommended_qty": 0,
                "human_ordered_qty": None,
            })
            continue  # skip normal path

        # --- Normal path (healthy / in-stock SKUs) ---
        raw_order_qty = max(0.0, target_stock - pipeline)
        recommended_order_qty = ceil_to_pack(raw_order_qty, pack_size)

        if args.trigger_order_id and trigger_demand.get(sku_id, 0) > 0:
            recommended_order_qty = ceil_to_pack(max(recommended_order_qty, trigger_demand[sku_id]), pack_size)

        # --- Cost / margin ---
        cost_total_usd = number(sku.get("cost_total_usd"))
        db_coa_usd = number(sku.get("cost_coa_usd"))

        # v1.4.0: per-SKU COA cost drives MOQ_QA_floor
        fixed_coa_per_vial = (
            number(effective_coa_usd) / recommended_order_qty
            if effective_coa_usd is not None and recommended_order_qty > 0
            else 0.0
        )
        loaded_cost_usd = cost_total_usd + fixed_coa_per_vial
        warnings = []
        if cost_total_usd <= 0:
            warnings.append("MISSING_COST_TOTAL_USD")
        if db_coa_usd <= 0 and effective_coa_usd is None:
            warnings.append("COA_COST_NOT_CONFIGURED")
        if personal_fraction >= 0.5:
            warnings.append("PERSONAL_USE_SKEW")

        sell_eur = number(sku.get("sell_eur"))
        margin_eur: float | None = None
        unit_gross_margin_eur: float | None = None
        if args.fx_usd_eur is not None:
            loaded_cost_eur = loaded_cost_usd * number(args.fx_usd_eur)
            margin_eur = round(sell_eur - loaded_cost_eur, 2)
            if sell_eur > 0:
                unit_gross_margin_eur = sell_eur - number(cost_total_usd) * number(args.fx_usd_eur)
            if sell_eur > 0 and margin_eur / sell_eur < args.min_margin_pct:
                warnings.append("LOW_MARGIN_AFTER_COA")
        else:
            if recommended_order_qty > 0:
                warnings.append("FX_REQUIRED_FOR_MARGIN")

        # --- Transfer gate (computed BEFORE economic batch so it reduces the PO shortfall) ---
        transfer_recommendation: dict[str, Any] | None = None
        transfer_qty = 0
        locs = stock_locations.get(sku_id, {})
        if locs and recommended_order_qty > 0 and len(locs) > 1:
            primary_loc = max(
                locs.keys(),
                key=lambda loc: (1 if "bucharest" in loc.lower() else 0, locs[loc]),
            )
            best_other: str | None = None
            best_surplus = 0.0
            total_transferable = 0.0
            for loc, qty in locs.items():
                if loc == primary_loc:
                    continue
                surplus = max(0.0, qty - applied_floor)
                total_transferable += surplus
                if surplus > best_surplus:
                    best_surplus = surplus
                    best_other = loc
            total_transferable = int(math.floor(total_transferable))
            if total_transferable > 0 and best_other is not None:
                transfer_qty = min(total_transferable, recommended_order_qty)
                transfer_recommendation = {"from": best_other, "qty": transfer_qty}

        po_shortfall = max(0, recommended_order_qty - transfer_qty)

        # --- Economic batch + shelf life (v1.4.0: use effective_coa_usd per SKU) ---
        moq_qa_floor: int | None = None
        shelf_life_cap_val: int | None = None
        coa_per_vial_usd: float | None = None

        if effective_coa_usd is not None and unit_gross_margin_eur is not None and unit_gross_margin_eur > 0:
            moq_qa_floor = math.ceil(effective_coa_usd / (coa_cap_fraction * unit_gross_margin_eur))
            coa_per_vial_usd = round(effective_coa_usd / moq_qa_floor, 4) if moq_qa_floor > 0 else None
        elif effective_coa_usd is not None and unit_gross_margin_eur is None:
            warnings.append("DATA_GAP")

        # economic_batch = max(MOQ_QA_floor, supplier_moq)
        candidates = [x for x in [moq_qa_floor, int(supplier_moq) if supplier_moq else None] if x is not None]
        economic_batch_val = max(candidates) if candidates else po_shortfall

        if forecast_daily > 0:
            shelf_life_cap_val = math.floor(forecast_daily * shelf_life_days * shelf_usage_cap)

        binding_constraint = "none"
        final_order_qty = 0
        if recommended_order_qty == 0:
            binding_constraint = "none"
        elif po_shortfall == 0:
            binding_constraint = "transfer"
        elif moq_qa_floor is not None and shelf_life_cap_val is not None and shelf_life_cap_val < moq_qa_floor:
            binding_constraint = "coa_uneconomic"
        else:
            raw_final = max(po_shortfall, economic_batch_val)
            capped = min(raw_final, shelf_life_cap_val) if shelf_life_cap_val is not None else raw_final
            final_order_qty = ceil_to_pack(capped, pack_size)
            if shelf_life_cap_val is not None and final_order_qty > shelf_life_cap_val:
                final_order_qty = int(shelf_life_cap_val)
            if shelf_life_cap_val is not None and capped == shelf_life_cap_val and shelf_life_cap_val < raw_final:
                binding_constraint = "shelf_life_cap"
            elif economic_batch_val > po_shortfall:
                binding_constraint = "economic_batch"
            else:
                binding_constraint = "reorder"

        economic_batch_detail = {
            "moq_qa_floor": moq_qa_floor,
            "shelf_life_cap": shelf_life_cap_val,
            "economic_batch": economic_batch_val,
            "coa_per_vial_usd": coa_per_vial_usd,
        }

        # --- Status ---
        is_no_demand = not args.plan_zero_demand and windows["90d"] <= 0

        if binding_constraint == "coa_uneconomic":
            status = "COA_UNECONOMIC"
        elif is_no_demand:
            status = "NO_DEMAND"
            warnings.append("NO_RECENT_CUSTOMER_DEMAND")
        elif transfer_recommendation is not None and po_shortfall == 0:
            status = "TRANSFER_FIRST"
        elif recommended_order_qty > 0 and pipeline <= reorder_point:
            status = "ORDER_NOW"
        elif target_stock > 0 and pipeline < target_stock:
            status = "WATCH"
        else:
            status = "OK"

        if "DATA_GAP" in warnings and status == "OK":
            status = "DATA_GAP"

        # SS_HEURISTIC warning always present
        warnings.append("SS_HEURISTIC")

        # --- Days of supply ---
        days_of_supply: float | None = None
        if forecast_daily > 0:
            days_of_supply = round((current_stock + incoming) / forecast_daily, 1)

        # --- Stack assumption (legacy) ---
        stack_assumption = None
        if args.stack_scenario_file and sku_code and sku_code in stack_by_sku:
            sa = stack_by_sku[sku_code]
            stack_assumption = {
                "assumption_driven_daily": round(sa["assumption_driven_daily"], 4),
                "per_stack": sa["per_stack"],
                "flag": sa.get("flag", "ASSUMPTION_DRIVEN"),
            }

        # v1.4.0 advisory fields
        replenishment_velocity = round(forecast_daily, 4)
        market_velocity = round(forecast_daily * (1.0 - personal_fraction), 4)

        recommendations.append(
            {
                "sku_id": sku_id,
                "code": sku_code,
                "name": sku.get("name"),
                "is_active": sku.get("is_active"),
                "status": status,
                "demand_state": demand_state,
                "censored_with_signal": censored_with_signal,
                "recommended_order_qty": recommended_order_qty,
                "reorder_volume": recommended_order_qty,
                "final_order_qty": final_order_qty,
                "order_boxes": math.ceil(final_order_qty / pack_size) if pack_size else final_order_qty,
                "binding_constraint": binding_constraint,
                "planning_lead_days": round(planning_lead_days, 1),
                "lead_time_sample_n": lead_time_sample_n,
                "days_of_supply": days_of_supply,
                "current_stock": current_stock,
                "stock_by_location": locs,
                "incoming_open_qty": incoming,
                "pipeline_stock": pipeline,
                "committed_reserved_qty": committed_reserved,
                "available_stock": available_stock,
                "customer_demand_30d": windows["30d"],
                "customer_demand_90d": windows["90d"],
                "days_observed": days_observed,
                "forecast_daily_demand": replenishment_velocity,
                "forecast_weekly_demand": round(forecast_daily * 7.0, 2),
                "replenishment_velocity": replenishment_velocity,
                "market_velocity": market_velocity,
                "personal_fraction": personal_fraction,
                "market_priority_tier": tier,
                "growth_priority": tier,
                "applied_floor": applied_floor,
                "minimum_stock": minimum_stock,
                "reorder_point": reorder_point,
                "target_stock": target_stock,
                "cost_total_usd": cost_total_usd,
                "cost_coa_usd_from_db": db_coa_usd,
                "effective_coa_usd": round(effective_coa_usd, 2) if effective_coa_usd is not None else None,
                "fixed_coa_per_vial_usd": round(fixed_coa_per_vial, 2),
                "loaded_cost_usd_for_new_order": round(loaded_cost_usd, 2),
                "sell_eur": sku.get("sell_eur"),
                "margin_eur_after_coa": margin_eur,
                "economic_batch_detail": economic_batch_detail,
                "transfer_recommendation": transfer_recommendation,
                "stack_assumption": stack_assumption,
                "stack_floor_applied": None,  # filled in joint-stack pass below
                "warnings": warnings,
            }
        )

        log_records.append(
            {
                "date": now.date().isoformat(),
                "sku_id": sku_id,
                "code": sku_code,
                "recommended_qty": final_order_qty,
                "human_ordered_qty": None,
            }
        )

    # =========================================================================
    # v1.4.0: JOINT STACK FLOORS (post-pass)
    # =========================================================================
    if cfg_stacks:
        # Index recommendations by code for fast lookup
        rec_by_code: dict[str, dict[str, Any]] = {
            r["code"]: r for r in recommendations if r.get("code")
        }
        for stack_name, members in cfg_stacks.items():
            # Validate members
            bad_members = [m for m in members if m not in snapshot_codes and m not in config_warnings]
            for bm in bad_members:
                config_warnings.append(f"STACK_UNKNOWN_COMPONENT: {stack_name}/{bm}")

            # Check if any member needs restock (pipeline_stock < applied_floor)
            stack_needs_restock = False
            for code in members:
                rec = rec_by_code.get(code)
                if rec is None:
                    continue
                if rec.get("pipeline_stock", 0) < rec.get("applied_floor", 0):
                    stack_needs_restock = True
                    break

            if not stack_needs_restock:
                continue

            # Lift all members to their full tier_floor (remove unproven cap)
            for code in members:
                rec = rec_by_code.get(code)
                if rec is None:
                    continue
                # skip censored/discovery path (no reorder machinery)
                if rec.get("status") == "PARKED":
                    if "STACK_PARTNER_RESTOCK" not in rec["warnings"]:
                        rec["warnings"].append("STACK_PARTNER_RESTOCK")
                    rec["stack_floor_applied"] = stack_name
                    continue

                sku_code_m = code
                sku_cfg_m = cfg_skus.get(sku_code_m, {})
                tier_m: str = sku_cfg_m.get("tier", "LOW")
                full_tier_floor_m: int = effective_tier_floors.get(tier_m, 2)

                # Only lift if applying stack raises the floor
                old_floor = rec.get("applied_floor", 0)
                new_floor = full_tier_floor_m  # remove unproven cap for stack

                if new_floor <= old_floor and rec.get("stack_floor_applied"):
                    continue  # already at or above this floor from another stack

                rec["applied_floor"] = new_floor

                # Recompute reorder math
                fd = rec["forecast_daily_demand"]
                pipeline_m = rec["pipeline_stock"]
                transfer_qty_m = rec.get("transfer_recommendation", {}).get("qty", 0) if rec.get("transfer_recommendation") else 0

                new_min_stock, new_rop, new_target, new_po_shortfall = _recompute_reorder(
                    fd, new_floor, planning_lead_days, review_days, safety_cover_days, pack_size, pipeline_m, transfer_qty_m
                )
                rec["minimum_stock"] = new_min_stock
                rec["reorder_point"] = new_rop
                rec["target_stock"] = new_target

                # Recompute final_order_qty using same economic batch logic
                # (shelf_life_cap and moq_qa_floor from existing economic_batch_detail)
                ebd = rec.get("economic_batch_detail", {})
                moq_qa_floor_m = ebd.get("moq_qa_floor")
                shelf_life_cap_m = ebd.get("shelf_life_cap")
                economic_batch_m = ebd.get("economic_batch") or new_po_shortfall

                if new_po_shortfall == 0:
                    new_final = 0
                    new_bc = "transfer"
                elif moq_qa_floor_m is not None and shelf_life_cap_m is not None and shelf_life_cap_m < moq_qa_floor_m:
                    new_final = 0
                    new_bc = "coa_uneconomic"
                else:
                    raw_final_m = max(new_po_shortfall, economic_batch_m)
                    capped_m = min(raw_final_m, shelf_life_cap_m) if shelf_life_cap_m is not None else raw_final_m
                    new_final = ceil_to_pack(capped_m, pack_size)
                    if shelf_life_cap_m is not None and new_final > shelf_life_cap_m:
                        new_final = int(shelf_life_cap_m)
                    new_bc = rec.get("binding_constraint", "reorder")

                rec["recommended_order_qty"] = ceil_to_pack(max(0.0, new_target - pipeline_m), pack_size)
                rec["reorder_volume"] = rec["recommended_order_qty"]
                rec["final_order_qty"] = new_final
                rec["binding_constraint"] = new_bc
                rec["stack_floor_applied"] = stack_name

                if "STACK_PARTNER_RESTOCK" not in rec["warnings"]:
                    rec["warnings"].append("STACK_PARTNER_RESTOCK")

                # Update status if now needs ordering
                if new_final > 0 and pipeline_m <= new_rop:
                    if rec["status"] not in ("ORDER_NOW", "COA_UNECONOMIC"):
                        rec["status"] = "ORDER_NOW"

    # =========================================================================
    # v1.4.0: BUDGET CEILING
    # =========================================================================
    budget_block: dict[str, Any] | None = None
    budget_exceeded = False

    if budget_cap_usd is not None:
        total_before = 0.0
        cost_missing_skus: list[str] = []
        for rec in recommendations:
            foq = rec.get("final_order_qty", 0)
            if foq <= 0:
                continue
            unit_cost = rec.get("cost_total_usd", 0.0)
            if unit_cost <= 0:
                cost_missing_skus.append(rec.get("code", ""))
                continue
            total_before += foq * unit_cost

        if total_before > budget_cap_usd:
            budget_exceeded = True
            # Trim growth-driven excess first.
            # velocity_need = max(0, target_stock - pipeline) without floor boost.
            # Growth-driven qty = final_order_qty - velocity_need (where floor drove excess).
            # We trim in descending growth-excess order until total <= cap.
            trimmed: list[dict[str, Any]] = []
            total_after = total_before

            # Build trim candidates: SKUs where applied_floor > velocity minimum
            # velocity_minimum_stock = ceil(forecast_daily * safety_cover_days)  (floor excluded)
            # velocity_driven_target = ceil(forecast_daily*(lead+review+safety)) + velocity_minimum_stock
            # velocity_need = max(0, velocity_driven_target - pipeline)
            trim_candidates: list[dict[str, Any]] = []
            for rec in recommendations:
                foq = rec.get("final_order_qty", 0)
                if foq <= 0:
                    continue
                unit_cost = rec.get("cost_total_usd", 0.0)
                if unit_cost <= 0:
                    continue
                fd = rec.get("forecast_daily_demand", 0.0)
                pipeline_r = rec.get("pipeline_stock", 0.0)
                vel_min_stock = math.ceil(fd * safety_cover_days) if fd > 0 else 0
                vel_target = math.ceil(fd * (planning_lead_days + review_days + safety_cover_days) + vel_min_stock)
                vel_need = ceil_to_pack(max(0.0, vel_target - pipeline_r), pack_size)
                growth_excess = max(0, foq - vel_need)
                if growth_excess > 0:
                    trim_candidates.append({
                        "rec": rec,
                        "vel_need": vel_need,
                        "growth_excess": growth_excess,
                        "unit_cost": unit_cost,
                    })

            # Sort by growth_excess desc (trim largest excess first)
            trim_candidates.sort(key=lambda x: -x["growth_excess"])

            for tc in trim_candidates:
                if total_after <= budget_cap_usd:
                    break
                rec = tc["rec"]
                vel_need = tc["vel_need"]
                old_foq = rec["final_order_qty"]
                unit_cost = tc["unit_cost"]
                # How much can we trim?
                max_trim_qty = old_foq - vel_need  # never below vel_need
                spend_excess = total_after - budget_cap_usd
                trim_by_spend = math.ceil(spend_excess / unit_cost)
                actual_trim = min(max_trim_qty, trim_by_spend)
                new_foq = max(vel_need, old_foq - actual_trim)
                if new_foq != old_foq:
                    total_after -= (old_foq - new_foq) * unit_cost
                    rec["final_order_qty"] = new_foq
                    trimmed.append({"code": rec.get("code"), "from": old_foq, "to": new_foq})

            budget_block = {
                "cap": budget_cap_usd,
                "total_before_usd": round(total_before, 2),
                "total_after_usd": round(total_after, 2),
                "trimmed": trimmed,
                "cost_missing_skus": cost_missing_skus,
            }
        else:
            budget_block = {
                "cap": budget_cap_usd,
                "total_before_usd": round(total_before, 2),
                "total_after_usd": round(total_before, 2),
                "trimmed": [],
                "cost_missing_skus": [],
            }

    # --- Priority sort (v1.3.0: DISCOVERY_CANDIDATE inserted after WATCH) ---
    # v1.4.3: final box normalization (after stack + budget passes)
    for _rec in recommendations:
        _foq = _rec.get("final_order_qty", 0)
        _rec["order_boxes"] = math.ceil(_foq / pack_size) if pack_size else _foq

    priority_order = {
        "ORDER_NOW": 0,
        "TRANSFER_FIRST": 1,
        "WATCH": 2,
        "PARKED": 8,
        "COA_UNECONOMIC": 4,
        "DATA_GAP": 5,
        "OK": 6,
        "NO_DEMAND": 7,
    }
    recommendations.sort(
        key=lambda row: (
            priority_order.get(row["status"], 9),
            -row["final_order_qty"],
            row.get("code") or "",
        )
    )

    # --- Recommendation log (change 7) ---
    if args.log_file:
        with open(args.log_file, "a", encoding="utf-8") as lf:
            for rec in log_records:
                lf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # --- Stock-state log (v1.3.0) ---
    if args.stock_state_log:
        with open(args.stock_state_log, "a", encoding="utf-8") as slf:
            for rec in state_log_records:
                slf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    top_verdict = "PASS_WITH_EXCEPTIONS" if open_restocks_without_items else "PASS"
    top_warnings = list(["OPEN_RESTOCKS_WITHOUT_STRUCTURED_ITEMS"] if open_restocks_without_items else [])
    if budget_exceeded:
        top_warnings.append("BUDGET_EXCEEDED")
        if top_verdict == "PASS":
            top_verdict = "PASS_WITH_EXCEPTIONS"

    return {
        "mode": "READ_ONLY",
        "verdict": top_verdict,
        "warnings": top_warnings,
        "config_warnings": config_warnings,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "as_of_utc": now.isoformat(),
        "budget": budget_block,
        "parameters": {
            # v1.4.0 new
            "sku_config": args.sku_config,
            "supplier_moq": supplier_moq,
            "coa_group_rate": cfg_coa_group_rate,
            "budget_cap_usd": budget_cap_usd,
            # Existing
            "planning_lead_days": round(planning_lead_days, 1),
            "observed_receipt_lt_days": observed_receipt_lt,
            "lead_time_sample_n": lead_time_sample_n,
            "supplier_quoted_lead_days": args.supplier_quoted_lead_days,
            "coa_readiness_lag_days": coa_readiness_lag,
            "lead_time_hard_floor_days": hard_floor,
            "safety_cover_days": safety_cover_days,
            "coa_cap_fraction": coa_cap_fraction,
            "shelf_life_days": shelf_life_days,
            "shelf_usage_cap": shelf_usage_cap,
            # v1.3.0 discovery params
            "discovery_cap": discovery_cap,
            "discovery_qty_override": discovery_qty_override,
            "stock_state_log": args.stock_state_log,
            # Kept / deprecated
            "lead_days_deprecated": args.lead_days,
            "safety_days_deprecated": args.safety_days,
            "review_days": review_days,
            "min_stock_floor": min_stock_floor,
            "demand_multiplier": args.demand_multiplier,
            "high_velocity_threshold_weekly_units": args.high_velocity_threshold_weekly_units,
            "high_velocity_multiplier": args.high_velocity_multiplier,
            "coa_fixed_usd_per_sku": coa_fixed_per_sku,
            "fx_usd_eur": args.fx_usd_eur,
            "round_to_pack_size": pack_size,
            "trigger_order_id": args.trigger_order_id,
            "plan_zero_demand": args.plan_zero_demand,
            "stack_scenario_file": args.stack_scenario_file,
            "log_file": args.log_file,
        },
        "source_counts": {
            "skus": len(snapshot.get("skus", [])),
            "stock_by_location": len(snapshot.get("stock_by_location", [])),
            "orders": len(snapshot.get("orders", [])),
            "order_items": len(snapshot.get("order_items", [])),
            "included_customer_order_items": included_order_items,
            "excluded_non_customer_order_items": excluded_order_items,
            "open_restock_items": open_restock_rows,
            "open_restocks_without_items": len(open_restocks_without_items),
        },
        "open_restocks_without_items": open_restocks_without_items,
        "recommendations": recommendations,
        "parked_skus": discovery_review,
        "excluded_skus": excluded_skus,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RUO read-only restock planner — stockout-censored demand v1.4.0")
    parser.add_argument("--input", help="snapshot JSON path; defaults to stdin unless --live is used")
    parser.add_argument("--output", help="write JSON report path; defaults to stdout")
    parser.add_argument("--live", action="store_true", help="fetch read-only snapshot from Supabase env vars")
    parser.add_argument("--as-of", help="ISO timestamp/date for demand windows")
    # v1.4.0 new args
    parser.add_argument("--sku-config", default=None, help="path to sku-config JSON (v1.4.0)")
    parser.add_argument("--budget-cap-usd", type=float, default=None, help="hard budget ceiling; trims growth excess first")
    # Deprecated lead/safety args (kept for backward compat)
    parser.add_argument("--lead-days", type=int, default=30, help="(deprecated) fallback lead days")
    parser.add_argument("--safety-days", type=int, default=14, help="(deprecated) alias for safety-cover-days")
    # New lead-time args
    parser.add_argument("--supplier-quoted-lead-days", type=float, default=None)
    parser.add_argument("--coa-readiness-lag-days", type=int, default=7)
    parser.add_argument("--lead-time-hard-floor-days", type=int, default=31)
    parser.add_argument("--safety-cover-days", type=int, default=14)
    parser.add_argument("--review-days", type=int, default=7)
    parser.add_argument("--min-stock-floor", type=int, default=5)
    parser.add_argument("--demand-multiplier", type=float, default=1.0)
    parser.add_argument("--high-velocity-threshold-weekly-units", type=float, default=8.0)
    parser.add_argument("--high-velocity-multiplier", type=float, default=1.25)
    parser.add_argument("--coa-fixed-usd-per-sku", type=float)
    parser.add_argument("--fx-usd-eur", type=float)
    parser.add_argument("--min-margin-pct", type=float, default=0.35)
    parser.add_argument("--round-to-pack-size", type=int, default=1)
    parser.add_argument("--trigger-order-id")
    parser.add_argument("--include-inactive", action="store_true")
    parser.add_argument("--plan-zero-demand", action="store_true")
    # Economic batch + shelf life
    parser.add_argument("--coa-cap-fraction", type=float, default=0.10)
    parser.add_argument("--shelf-life-days", type=int, default=730)
    parser.add_argument("--shelf-usage-cap", type=float, default=0.8)
    parser.add_argument("--supplier-moq", type=float, default=None)
    # Stack scenario
    parser.add_argument("--stack-scenario-file", default=None, help="JSON file with stack uptake assumptions")
    # Recommendation log
    parser.add_argument("--log-file", default=None, help="append-only JSONL log of recommendations")
    # v1.3.0: discovery + stock-state log
    parser.add_argument("--discovery-cap", type=int, default=10,
                        help="maximum discovery order qty for censored SKUs (default 10)")
    parser.add_argument("--discovery-qty", type=int, default=None,
                        help="override computed discovery qty (still capped by --discovery-cap)")
    parser.add_argument("--stock-state-log", default=None,
                        help="append-only JSONL path for per-SKU stock-state history")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    snapshot = load_snapshot(args)
    report = build_report(snapshot, args)
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
