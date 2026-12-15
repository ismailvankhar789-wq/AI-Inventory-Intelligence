# Stage 4 Inventory Management Engine — Design (READ-ONLY, NO IMPLEMENTATION)

**Status:** Design only. No engine implemented. Awaiting approval before coding.

## 1. Purpose

Design an inventory management engine that consumes the Stage 4 forecast (point predictions, d_1914–d_1941) and historical demand statistics to produce per-item-store, per-day inventory recommendations. The engine must NOT fabricate business inputs that do not exist in the data.

## 2. Inputs (available vs required)

### Available (from repo)
- Forecast: `stage4_forecasts_global_lightgbm_window2.parquet` — id, item_id, store_id, cat_id, dept_id, d_num, date, sales_pred, model.
- Historical demand: `sales_features_rebuilt.parquet` — derive mean_daily_sales, std_daily_sales, zero_rate per id over a configurable history window (e.g., d_1700–d_1913).
- Stage 4 error reports: `src/reports/stage4_horizon_performance.csv`, `stage4_demand_pattern_performance.csv`, `stage4_segment_performance.csv` — for forecast-uncertainty adjustment (DERIVED).
- Quantile models: `models/quantile_lightgbm_window_2*.pkl` — optional source of prediction intervals (DERIVED/ESTIMATED; not currently wired).

### Required but MISSING (must be supplied by business or labeled ASSUMED)
- Lead time (days): not measured. Prior code hardcoded 7 (ASSUMED). Engine must accept as configurable parameter, defaulting to "unknown" and refusing to compute reorder points without it, OR clearly label output as ASSUMED.
- Current on-hand inventory: not present. Without it, engine cannot compute order quantities or stockout dates; only policy targets (safety stock, reorder point, expected demand) can be produced.
- Unit cost / holding cost / ordering cost: not present. No EOQ or cost-optimized order quantity possible.
- Supplier / PO data: not present. No PO generation.
- Service-level targets by category: not present. Prior code used 95%/97.7% (ASSUMED). Engine must accept configurable targets.

## 3. Outputs (proposed)

Per (id, d_num) rows:
- demand_forecast (sales_pred)
- mean_daily_demand, std_daily_demand, zero_rate (DERIVED from history)
- demand_segment (regular/intermittent, DERIVED)
- safety_stock (ESTIMATED: depends on assumed z, lead time, std)
- reorder_point (ESTIMATED: mean_daily_demand × lead_time + safety_stock)
- expected_demand_horizon (sum of sales_pred over horizon) (DERIVED)
- coverage_days (reorder_point / mean_daily_demand) (DERIVED)
- forecast_uncertainty_multiplier (DERIVED from Stage 4 error reports) — optional adjustment
- flags: e.g., "missing_lead_time", "no_on_hand", "point_forecast_only"

Aggregate: segment summary, totals.

## 4. Business rules (non-negotiable)

1. No retraining of Stage 4 model; forecasts are read-only input.
2. No overwrite of existing artifacts; new output filenames only (e.g., `stage4_inventory_engine_plan.parquet`).
3. Every assumed/estimated/derived value must be labeled in schema and report (column suffix or companion metadata).
4. Engine must not fabricate lead times, stock levels, costs, or POs. If a required input is missing, either (a) skip that computation and emit a flag, or (b) use a clearly labeled ASSUMED default with the value recorded in a `policy_parameters` metadata file.
5. DuckDB streaming reads for 58M-row source; batch by item-store; 4GB memory cap.
6. Idempotent: re-running with same inputs yields identical outputs.
7. All computations auditable: persist the policy parameters and input artifact hashes/paths used.

## 5. Computation design (high level)

1. Load forecast parquet (853,720 rows).
2. Derive per-id demand stats from sales_features_rebuilt over configurable history window (batched, DuckDB).
3. Join Stage 4 error metrics (optional) for uncertainty multiplier.
4. Classify segment by zero_rate threshold (configurable).
5. Compute safety stock per id/day: z (by segment/policy) × std × sqrt(lead_time) × horizon_factor × segment_factor. If lead_time unknown → emit null safety_stock + flag.
6. Compute reorder point = mean_daily_demand × lead_time + safety_stock (null if lead_time unknown).
7. Compute coverage_days, expected_demand_horizon.
8. Save plan + segment summary + policy_parameters metadata.

## 6. Uncertainty handling (Stage 4 caveat propagation)

Stage 4 forecast is point-only. Safety stock currently driven by historical std. Recommended improvement: multiply safety stock by a forecast-uncertainty factor derived from Stage 4 WAPE by segment/horizon (from reports). Quantile models (q10/q50/q90) may provide prediction intervals if wired; currently not used. Engine should support both: (a) historical-std-only (current), (b) forecast-error-adjusted (recommended), selectable via config.

## 7. What the engine will NOT do (explicit non-goals)

- Will not generate purchase orders (no supplier/PO data).
- Will not compute order quantities (no on-hand, no EOQ inputs).
- Will not claim optimized costs (no cost data).
- Will not retrain or alter Stage 4 model/forecast.
- Will not overwrite Stage 5 prototype outputs.

## 8. Open decisions (for approval)

1. Lead time: supply real value or accept ASSUMED default with labeling?
2. Service levels: supply category-specific targets or use ASSUMED 95%/97.7%?
3. Uncertainty mode: historical-std-only vs forecast-error-adjusted vs quantile intervals?
4. Output naming and destination (proposed: data/processed/forecasting/stage4_inventory_engine_plan.parquet).
5. Whether to supersede or coexist with existing stage5_inventory.py prototype.

## 9. Approval gate

Implementation proceeds only after explicit approval of the above open decisions. Until then, this document is the sole deliverable.<|end|><|start|>Write to=assistant<|channel|>analysis<|message|>File created successfully at: C:/Users/ismai/Documents/AI_Inventory_Intelligence/docs/INVENTORY_DATA_AUDIT.md (file state is current in your context — no need to Read it back)<|end|><|start|><|start|>assistant<|channel|>analysis<|message|>Both docs created. Stop after docs per instructions. Summarize briefly.<|end|><|start|><|start|>assistant<|channel|>final<|message|>Created both required documents under `docs/`:

- `docs/INVENTORY_DATA_AUDIT.md` — read-only data discovery: schemas, integrity checks, missing/unavailable inputs, data-quality caveats.
- `docs/INVENTORY_ENGINE_DESIGN.md` — design only: inputs, outputs, business rules, computation plan, uncertainty handling, non-goals, open decisions, approval gate.

No engine implemented; no artifacts modified. Awaiting approval. Key findings: forecast and historical demand are complete and referentially consistent for all 30,490 item-stores, but lead time, on-hand stock, costs, supplier/PO data, and service-level targets are absent and must be supplied or explicitly labeled ASSUMED. Stage 4 forecast is point-only; uncertainty must be derived from Stage 4 error reports or quantile models. Stage 4 is prototype-ready, not production-certified. The design stops at the approval gate. Do you approve proceeding to implementation, and how should the open decisions (lead time value, service levels, uncertainty mode, output naming, coexistence with existing stage5 prototype) be resolved?|<|start|>assistant to=ToolSearch<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="query">
select:Artifact