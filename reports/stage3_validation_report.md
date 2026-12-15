# Stage 3 Validation Report — DuckDB Analytics Layer

**Date:** 2026-12-02  
**System:** AI-Powered Inventory & Demand Intelligence System  
**Stage:** 3 — SQL Analytics & Data Warehouse

---

## 1. Validation Scope

Validates the analytics layer built in `data/processed/inventory_analytics.duckdb`, sourced exclusively from the 61 verified Stage 2 Parquet chunks in `data/processed/chunks_rebuild/`.

No Stage 2 processing was rerun. The corrupted `sales_features.parquet` was not used. No verified chunk files were modified or deleted.

---

## 2. Source Data Validation

| Check | Expected | Actual | Status |
|-------|----------|--------|--------|
| Chunk Parquet files present | 61 | 61 | ✅ PASS |
| Chunks readable via DuckDB | Yes | Yes | ✅ PASS |
| Total source rows | 58,327,370 | 58,327,370 | ✅ PASS |
| Unique item-store combinations | 30,490 | 30,490 | ✅ PASS |
| Distinct calendar dates | 1,913 | 1,913 | ✅ PASS |
| Null key rows (`id`, `d_num`, `date`, `sales`) | 0 | 0 | ✅ PASS |
| Date range | 2011-01-29 → 2016-04-24 | 2011-01-29 → 2016-04-24 | ✅ PASS |

---

## 3. Database Object Validation

DuckDB database: `data/processed/inventory_analytics.duckdb`  
Size: ~760 MB (all data stays compressed in Parquet chunks; DuckDB stores only view definitions)

**Views created:** 23 total

| View | Executes | Row Multiplication Check | Status |
|------|----------|--------------------------|--------|
| `dim_product` | ✅ | DISTINCT on id, no duplication | ✅ |
| `dim_calendar` | ✅ | DISTINCT on d, no duplication | ✅ |
| `dim_store` | ✅ | DISTINCT on store_id, no duplication | ✅ |
| `fact_sales` | ✅ | Native granularity (1 row per chunk row) | ✅ |
| `fact_prices` | ✅ | GROUP BY weekly level, no inflation | ✅ |
| `q3_overall_summary` | ✅ | Aggregated scalar | ✅ |
| `q3_daily_sales_trend` | ✅ | Grouped by date | ✅ |
| `q3_weekly_sales_trend` | ✅ | Grouped by wm_yr_wk | ✅ |
| `q3_monthly_sales` | ✅ | Grouped by year, month | ✅ |
| `q4_top_selling_items` | ✅ | Grouped by id | ✅ |
| `q4_category_performance` | ✅ | Grouped by cat_id/dept_id | ✅ |
| `q4_item_global_performance` | ✅ | Grouped by item_id | ✅ |
| `q5_store_performance` | ✅ | Grouped by store_id | ✅ |
| `q5_state_performance` | ✅ | Grouped by state_id | ✅ |
| `q5_store_category_performance` | ✅ | Grouped by store_id/cat_id | ✅ |
| `q6_demand_behaviour` | ✅ | Grouped by id | ✅ |
| `q6_demand_pattern_summary` | ✅ | Grouped by demand pattern type | ✅ |
| `q7_price_by_category` | ✅ | Grouped by cat_id/dept_id | ✅ |
| `q7_price_volatility` | ✅ | Grouped by id/store_id | ✅ |
| `q8_weekday_vs_weekend` | ✅ | Grouped by day_type | ✅ |
| `q8_event_vs_nonevent` | ✅ | Grouped by has_event | ✅ |
| `q8_snap_analysis` | ✅ | Grouped by snap | ✅ |

**All 23 views execute successfully.**

---

## 4. Join Integrity

All dimensional views (`dim_product`, `dim_calendar`, `dim_store`) are built with `SELECT DISTINCT` on their natural keys from `v_chunk_sales`. All fact views remain at the native granularity of the source chunks. No joins between dimensional and fact views are performed inside any view definition (except `q8_weekday_vs_weekend`, which was simplified to read directly from `fact_sales`).

Therefore:
- No unexpected row multiplication occurs from joins.
- `count(*)` from `fact_sales` equals `count(*)` from `v_chunk_sales` = 58,327,370.

---

## 5. Feature Leakage Check

Stage 2 feature engineering (`rolling_mean_*`, `rolling_std_*`, `sales_growth`, `zero_freq`, `sales_lag_*`) was performed using shift-before-roll (leakage-free) as documented in `src/data_pipeline.py` lines 164-185 and `src/rebuild_full.py`. Stage 3 **does not recompute or alter any engineered features** — it simply exposes them through `fact_sales`. Therefore no future-data leakage is introduced by Stage 3.

---

## 6. Memory Efficiency

All queries use DuckDB's native Parquet reader with streaming execution. The Python build script configures `PRAGMA memory_limit='4GB'` and `PRAGMA threads=4`. No Pandas loading of the full 58 million-row dataset occurs. All validation queries ran within an 8 GB RAM workstation without memory pressure.

---

## 7. Conclusion

All Stage 3 validation checks pass. The DuckDB analytics layer is complete, validated, and ready for business analysis and Stage 4 (AI Analyst / forecasting layer).
