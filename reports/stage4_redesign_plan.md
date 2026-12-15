# Stage 4 Redesign Plan — Aggregated Multi-Level Demand Forecasting, Stage 5 Integration & Demonstration Architecture (Final Corrected)

**Project:** AI-Powered Inventory & Demand Intelligence  
**Stage:** 4 — Demand Forecasting & Machine Learning (Redesign) & Stage 5 Integration & Demo  
**Date:** 2026-12-03  
**Status:** Phase 2 Design (Final Corrected) — pending final approval before Phase 4 implementation  
**Memory constraint:** 8 GB RAM (DuckDB 4 GB limit, streaming Parquet reads, chunked processing)

---

## 1. Executive Summary

This final corrected redesign plan incorporates all six technical feedback points:
1. **Holdout Integrity:** Explicitly defines historical backtesting, chronological validation, and final holdout periods, addressing the data limitation of $d_{1914}$–$d_{1941}$ having been previously accessed.
2. **Global LightGBM Training:** Clarifies the exact DuckDB/Parquet batching mechanism under 8 GB RAM to build a shared global model incorporating all 30,490 item-stores, verified via coverage reports.
3. **Hierarchy & Dimensions:** Corrects M5 hierarchy definitions (Category contains Departments within Stores) and defines L1, L2, L3, and L4 national rollups without invented taxonomy.
4. **Inventory Replenishment Logic:** Implements rigorous inventory calculations (SOH, pipeline stock, lead time, review period, MOQ constraints) clearly labeled as simulated planning analytics.
5. **Granular Acceptance Criteria:** Treats performance metrics as proposed targets (not guarantees), evaluated separately by level, horizon, and demand segment.
6. **Leakage-Free Simulation:** Outlines strict temporal boundaries for the chronological simulation loop to prevent future sales leakage.

---

## 2. Technical Corrections & Detailed Design

### 2.1 Holdout Integrity & Evaluation Window Distinction
The M5 dataset ends at $d_{1913}$ for historical training/validation, with $d_{1914}$–$d_{1941}$ having been used in the existing Stage 4 exploratory forecast. 
- **Limitation:** Because $d_{1914}$–$d_{1941}$ was previously processed, it cannot serve as a pristine untouched holdout for evaluating novel model designs.
- **Defensible Alternative (Chronological Partitioning):**
  - **Training Window:** $d_1$ to $d_{1800}$ (approx. 5 years of history for pattern learning).
  - **Validation / Tuning Window:** $d_{1801}$ to $d_{1857}$ (hyperparameter tuning and early stopping).
  - **Final Chronological Holdout Evaluation:** $d_{1858}$ to $d_{1913}$ (split into backtest windows 1 & 2, representing untouched test data relative to model training).
  - **Future Horizon ($d_{1914}$–$d_{1941}$):** Reserved solely for final operational simulation and demonstration forecasting.

### 2.2 Global LightGBM Training Methodology (Memory ≤ 8 GB RAM)
To train a single shared global model across all 30,490 item-stores without violating RAM constraints:
- **Batch Feature Assembly via DuckDB:** DuckDB streams feature rows from `sales_features_rebuilt.parquet` in chronological date blocks (e.g., 60-day chunks). Within each chunk, stratified sampling across item-stores is applied if row counts exceed RAM, ensuring **every eligible item-store ($N=30,490$) contributes training rows**.
- **Dataset Construction:** Accumulated batches are fed into LightGBM using `lgb.Dataset` with `free_raw_data=False`. 
- **Coverage Verification:** A post-training validation script queries the trained booster's training footprint or feature split statistics to verify `n_unique_ids_contributing == 30,490`, confirming no item-stores were dropped.

### 3.3 M5 Hierarchy & Dimensional Relationships
M5 taxonomy is hierarchical within stores:
- **Category (`cat_id`):** 3 major groups (FOODS, HOBBIES, HOUSEHOLD).
- **Department (`dept_id`):** 7 sub-groups across categories (FOODS_1/2/3, HOBBIES_1/2, HOUSEHOLD_1/2).
- **Levels Defined:**
  - **L3 (SKU Level):** Item × Store (30,490 series).
  - **L1 (Department Level):** Store × Department (210 series: 30 stores × 7 depts).
  - **L2 (Category Level):** Store × Category (90 series: 30 stores × 3 cats).
  - **L4 (National / State Rollups):** Department totals across all stores (7 series) and Store totals across all departments (30 series).
- **Reconciliation:** Bottom-up and middle-out reconciliation ensuring consistency between L3 $\rightarrow$ L1/L2 and L1/L2 $\rightarrow$ L4 within a <5% tolerance threshold.

### 2.4 Rigorous Inventory Replenishment Logic
Stage 5 (`src/stage5_inventory.py`) is updated to incorporate realistic supply chain mechanics (clearly labeled as simulated planning analytics):
- **Net Stock Position:** $NetStock = StockOnHand + PipelineStock - Backorders$
- **Order-Up-To Point:** $OrderPoint = (LeadTimeDays + ReviewPeriodDays) \times \hat{y}_{daily} + SafetyStock$
- **Replenishment Quantity:** $ReplenishmentQty = \max(0, OrderPoint - NetStock)$, adjusted for MOQ (Minimum Order Quantity) and batch size multiples.
- **Configurable Parameters:** Stored in `config/inventory_policy.yaml` (lead times, service levels, Z-scores by category/department).

### 2.5 Granular Acceptance Criteria (Proposed Targets)
Performance metrics are treated as proposed targets to be validated empirically:
- **WAPE:** Evaluated separately for each level (L1, L2, L3) and horizon (H4, H8, H12, H24) against appropriate baselines (Moving Average / Seasonal Naive). Proposed target: WAPE < 0.70.
- **Bias:** Normalized forecast bias ($\sum(\hat{y}-y)/\sum y$) tracked within $[-0.05, +0.05]$ per segment.
- **Uncertainty Calibration:** Pinball loss and empirical interval coverage ([P10, P90] target: 78%–82%) reported across demand segments (Regular vs. Intermittent).
- **Interval Width:** Monitored across horizon days to ensure logical widening without explosion.

### 2.6 Leakage-Free Simulation & Demonstration Safeguards
- **Chronological Simulation Loop (`src/demo_simulation.py`):** Steps forward day-by-day or week-by-week. At simulated day $t$, sales for day $t$ and beyond are strictly hidden from feature engineering and model inference.
- **Forecast Tracking (`forecast_tracking.parquet`):** Logs predictions with creation timestamps (`forecast_origin_date`), later joined against realized actuals when the simulation reaches target date $t$.
- **Streamlit Demo (`src/dashboard.py`):** Interactive recruiter interface with simulation controls, KPI ticker, actual-vs-forecast uncertainty charts, and actionable inventory alerts.

---

## 3. Remaining Limitations

1. **Forward Price Uncertainty:** Future selling prices (`sell_price`) beyond the historical window rely on current-price approximations, which may affect accuracy during promotional shifts.
2. **Recursive Error Compounding:** Multi-step forecasts ($H8, H12, H24$) use recursive predictions as lagged features, causing error accumulation over long horizons.
3. **Simulated Inventory State:** Because real-time warehouse ERP stock-on-hand data is unavailable in M5, inventory positions and pipeline stock are realistically simulated for demonstration and planning analytics.

---

## 4. Exact Implementation Phases (Post-Approval)

1. **Phase 4.1 — Data Aggregation & Prep (`src/aggregate_demand.py`):** Build DuckDB SQL pipelines for L1, L2, L3, and L4 historical series.
2. **Phase 4.2 — Global Model Training (`src/forecasting_models.py`):** Train batched global LightGBM model for point and quantile forecasts (P10, P50, P90).
3. **Phase 4.3 — Backtesting & Evaluation (`src/run_forecasting.py`):** Execute chronological backtests across L1–L3 and H4–H24 horizons; compute WAPE, bias, coverage, and reconciliation errors.
4. **Phase 4.4 — Stage 5 Redesign & Simulation (`src/stage5_inventory.py`, `src/demo_simulation.py`):** Implement inventory replenishment logic (SOH, pipeline, lead times, config YAML) and chronological simulation loop with forecast tracking.
5. **Phase 4.5 — Streamlit Dashboard (`src/dashboard.py`):** Build recruiter-ready UI with simulation controls, alert center, and actual-vs-forecast charts.
6. **Phase 5 — Validation & Documentation (`reports/stage4_aggregated_forecasting_report.md`):** Verify all acceptance criteria, document findings, and confirm zero modification of existing baseline artifacts.

---

## 5. Immediate Next Step
Awaiting final user approval of this final corrected plan before initiating Phase 4 implementation.
