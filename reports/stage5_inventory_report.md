# Stage 5 Inventory Optimisation Report

**Date:** 2026-12-02  
**System:** AI-Powered Inventory & Demand Intelligence  
**Stage:** 5 — Inventory Optimisation  
**Execution:** Local Python, DuckDB streaming Parquet reads, Pandas aggregation — no web access, no cloud services.

## Executive Summary

Stage 5 computes per-item-store safety stock, reorder points, and inventory plans for the 28-day forecast horizon (d_1914–d_1941 / 2016-04-25 → 2016-05-22), using Stage 4 LightGBM forecasts as the demand input. No model retraining occurs; Stage 4 artefacts are treated as read-only.

**Scope:** 30,490 item-stores × 28 days = 853,720 plan rows  
**Method:** Memory-conscious DuckDB streaming reads with batched processing (5,000 item-stores per batch), suitable for 8 GB RAM  
**Safety stock formula:** z × σ_daily × √lead_time × horizon_factor × segment_factor  
**Service levels:** Regular 95% (z=1.645), Intermittent 97.7% (z=2.0)  
**Lead time:** 7 days  
**Horizon factor:** linear ramp 1.0× (day 1) → 1.182× (day 28), matching measured 18.2% recursive degradation

## Results

| Metric | Value |
|---|---|
| Item-stores planned | 30,490 |
| Plan rows | 853,720 |
| Forecast horizon | d_1914–d_1941 (28 days) |
| Total expected units (28-day horizon) | 1,396,303 |
| Total safety stock (day 1) | 241,092 units |
| Total safety stock (day 28) | 284,971 units |
| Safety stock growth (day 1 → day 28) | 18.2% |
| Regular item-stores (≤50% zero sales) | 10,548 |
| Intermittent item-stores (>50% zero sales) | 19,942 |

## Segment Summary

| Segment | Item-stores | Mean daily sales | Mean zero rate | Mean SS day 1 | Mean SS day 28 | Mean reorder point | Expected units (horizon) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Regular | 10,548 | 2.97 | 0.29 | 10.89 | 12.87 | 32.63 | 946,444 |
| Intermittent | 19,942 | 0.42 | 0.75 | 6.33 | 7.48 | 9.87 | 449,859 |

## Methodology

### Demand Statistics

Per-item-store mean daily sales, standard deviation, and zero rate computed from recent history (d_1700–d_1913) via DuckDB streaming reads over `data/processed/sales_features_rebuilt.parquet`. Processing batched by item-store (BATCH_SIZE=5,000) to cap memory usage.

### Segment Classification

- **Regular:** zero rate ≤ 50% → service level 95%, z=1.645, segment multiplier 1.0×
- **Intermittent:** zero rate > 50% → service level 97.7%, z=2.0, segment multiplier 1.5×

Intermittent item-stores dominate (19,942 of 30,490, ~65%), consistent with Stage 4 findings that intermittent demand has ~2× the WAPE of regular demand.

### Safety Stock

```
safety_stock = z × σ_daily × √lead_time × horizon_factor × segment_factor
```

Horizon factor ramps linearly from 1.0 at day 1 (d_1914) to 1.182 at day 28 (d_1941), reflecting the measured 18.2% recursive forecast degradation from week 1 to week 4. Later horizon days receive proportionally more buffer.

### Reorder Point

```
reorder_point = mean_daily_sales × lead_time + safety_stock
```

### Coverage

`coverage_days = reorder_point / mean_daily_sales` indicates how many forecast days of demand the reorder point covers.

## Outputs

| File | Description |
|---|---|
| `data/processed/forecasting/stage5_inventory_plan.parquet` | Full per-item-store-per-day plan (853,720 rows) |
| `data/processed/forecasting/stage5_inventory_plan.csv` | CSV copy of the plan |
| `data/processed/forecasting/stage5_segment_summary.csv` | Segment-level summary (regular vs intermittent) |

### Plan columns

`id`, `d_num`, `date`, `sales_pred`, `model`, `mean_daily_sales`, `std_daily_sales`, `zero_rate`, `demand_segment`, `is_intermittent`, `z_score`, `service_level`, `day_offset`, `horizon_factor`, `lead_time_days`, `safety_stock`, `reorder_point`, `coverage_days`

## Methodology Audit Remediation

Stage 5 directly addresses the Stage 4 methodology audit recommendations:

1. **Horizon-aware safety stock** — Buffer grows 1.0× at day 1 → 1.182× at day 28, matching measured 18.2% recursive degradation. Later horizon days (d_1934–d_1941) carry more buffer for lower confidence.

2. **Segment-differentiated policies** — Intermittent demand (>50% zeros) receives a higher service level (97.7% vs 95%), higher z-score (2.0 vs 1.645), and 1.5× safety stock multiplier vs regular demand.

3. **True future dates** — Plans computed on d_1914–d_1941, the same true future dates as Stage 4 forecasts (not historical backtest dates).

4. **No retraining** — Stage 4 LightGBM model and forecasts used as read-only input; no model retraining performed.

## Notes

- Stage 4 is prototype-ready, not production-certified (per Stage 4 deep validation verdict A with caveats). Stage 5 outputs inherit those caveats.
- LightGBM is not installed in the current Python environment; Stage 5 uses existing Stage 4 forecast artefacts only.
- No existing Stage 4 files were modified.
