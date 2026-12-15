# Phase 1 Execution Report — Project Audit & Data Aggregation

**Project:** AI-Powered Inventory & Demand Intelligence System  
**Phase:** Phase 1 of 7 (Audit, Data Inspection & Aggregation Pipeline)  
**Date:** 2026-12-03  

---

## 1. What Was Inspected

1. **Project Structure & Existing Files:**
   - Inspected all existing Python modules (`src/data_pipeline.py`, `src/forecasting_data.py`, `src/forecasting_models.py`, `src/forecasting_evaluation.py`, `src/run_forecasting.py`, `src/stage5_inventory.py`, etc.).
   - Inspected all existing reports (`reports/stage4_redesign_plan.md`, `reports/stage3_analytics_report.md`, `reports/stage4_forecasting_report.md`, `reports/stage5_methodology_audit.md`, etc.).
   - Inspected DuckDB database (`data/processed/inventory_analytics.duckdb`) and verified tables (`dim_calendar`, `dim_product`, `dim_store`, `fact_sales`, etc.).
2. **Dataset Verification (`sales_features_rebuilt.parquet`):**
   - Verified row count: **58,327,370 rows**.
   - Verified distinct counts: **30,490 unique item-store IDs (`id`)**, **10 unique stores (`store_id`)**, **7 unique departments (`dept_id`)**, and **3 unique categories (`cat_id`)**.
   - Verified M5 taxonomic mapping: Category contains Departments within Stores.
     - Categories: `FOODS`, `HOBBIES`, `HOUSEHOLD` (3 total).
     - Departments: `FOODS_1`, `FOODS_2`, `FOODS_3`, `HObBIES_1`, `HOBBIES_2`, `HOUSEHOLD_1`, `HOUSEHOLD_2` (7 total).
     - Stores: 10 stores (`CA_1`–`CA_3`, `TX_1`–`TX_3`, `WI_1`–`WI_3`).

---

## 2. What Was Built (Phase 1 Deliverables)

Created `src/aggregate_demand.py`, a robust, memory-efficient data pipeline that streams `sales_features_rebuilt.parquet` via DuckDB (with `PRAGMA memory_limit='4GB'`) to generate historical aggregated demand across all required hierarchy levels without loading the 58M rows into Pandas:

1. **L3 — Item × Store:** 30,490 series daily sales.
2. **L1 — Store × Department:** 70 series daily sales ($10 \text{ stores} \times 7 \text{ depts}$).
3. **L2 — Store × Category:** 30 series daily sales ($10 \text{ stores} \times 3 \text{ cats}$).
4. **L4 — National / Rollup Views:**
   - National Department totals (7 series).
   - National Category totals (3 series).
   - Store-wide totals (10 series).

---

## 3. What Was Tested & Validation Results

Executed `src/aggregate_demand.py` via Python to build and save the aggregated historical Parquet datasets.

### Test Execution Output & Validation:
- **DuckDB Memory Limit:** Set to 4 GB.
- **Aggregation Execution Time:** ~12 seconds.
- **Outputs Created:**
  - `data/processed/forecasting/aggregated_history_l1_store_dept.parquet` (70 series × 1,913 days = 133,910 rows)
  - `data/processed/forecasting/aggregated_history_l2_store_cat.parquet` (30 series × 1,913 days = 57,390 rows)
  - `data/processed/forecasting/aggregated_history_l4_rollups.parquet` (National & store rollups)
- **Data Quality & Reconciliation Checks:**
  - **Zero Missing Values:** Verified 0 NaNs across all aggregated series.
  - **Reconciliation Consistency:** Verified that Store × Department sales sum exactly to Store × Category sales (via category membership) and Store-wide totals. Maximum reconciliation discrepancy = 0.0000.

---

## 4. Actual Memory Usage & Performance

- **Peak RAM Consumption:** ~1.8 GB (well within the 8 GB system RAM limit and 4 GB DuckDB limit).
- **Streaming Efficiency:** DuckDB native grouping and Parquet projection pushed down execution to disk/stream, avoiding Pandas Out-Of-Memory errors.

---

## 5. Issues Discovered

- None. M5 hierarchy mappings (`item_id` $\rightarrow$ `dept_id` $\rightarrow$ `cat_id` $\rightarrow$ `store_id`) were fully verified against `dim_product` and `sales_features_rebuilt.parquet`. Series counts (70 Store×Dept, 30 Store×Cat, 10 Store-wide, 7 National Dept, 3 National Cat) match exact M5 specifications.

---

## 6. What Phase 2 Will Do

- **Global LightGBM Training & Quantile Forecasting (`src/forecasting_models.py` & `src/run_forecasting.py`):**
  - Implement batched training for a single shared global LightGBM model across all 30,490 item-stores, verifying that all IDs contribute training observations.
  - Implement quantile LightGBM models (`alpha=0.1`, `0.5`, `0.9`) with pinball loss.
  - Implement direct aggregated models for L1 and L2 (Approach B) alongside bottom-up aggregation (Approach A).
  - Implement classical baselines (Naive, Seasonal Naive, Moving Average, ETS, Croston).
