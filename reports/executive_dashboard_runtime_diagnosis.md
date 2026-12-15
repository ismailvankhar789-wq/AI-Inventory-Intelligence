# Executive Dashboard Runtime Diagnosis Report

## 1. Executive Summary & Diagnosis Objective
This diagnostic report investigates why the Streamlit Executive Dashboard (Module 1) renders only its title and sidebar while the main content area remains blank. In accordance with the review directives, this analysis was performed via **READ-ONLY code inspection and trace analysis** without modifying files, restarting servers, or retraining models.

---

## 2. Complete Execution Path Trace for Module 1

1. **Page Selection:** 
   - `app.py` loads modules in sidebar navigation (`MODULES[0] = "1. Executive Dashboard"`).
   - When selected, `module == MODULES[0]` evaluates to `True` (line 1649).

2. **Data Loading (`dal.load_inventory_plan()`):**
   - Calls `DataAccessLayer.load_inventory_plan()` in `src/data_access.py` (line 82).
   - Locates `stage5_inventory_plan_v2.parquet` (or v1 fallback) and executes a DuckDB read: `SELECT * FROM read_parquet('{path}')`.
   - Derives `item_id` and `store_id` from the 6-part M5 composite `id` format (`FOODS_1_001_CA_1_validation`).

3. **Filter Widget Rendering:**
   - Populates multiselect options for Stores (`all_stores`), Products (`all_products`), and Demand Segments (`all_segments`).
   - Renders interactive filter multiselects and forecast horizon selectbox inside a container.

4. **Filtering & Horizon Slicing:**
   - Filters `df_plan` based on user selections.
   - Slices `filtered_df` by `d_num <= d_min + horizon_days - 1`.

5. **KPI Calculation & Rendering:**
   - Computes aggregations (`sales_pred.sum()`, `safety_stock`, `reorder_point`, etc.) across `df_d1` and `df_dn`.
   - Renders 8 metric cards across two rows using `st.metric()` with `_format_large_number()`.

6. **Charts & Visualizations:**
   - Renders **Demand Overview** (Plotly line chart with linear trend, and segment bar chart).
   - Renders **Top 10 Stores by Historical Sales** horizontal bar chart (`_load_store_historical_sales`).
   - Renders **Inventory Health & Buffer Distribution** histograms with KDE and threshold shading.
   - Renders **Operational Risk Heatmap** and **Actionable Insights** cards.

---

## 3. Potential Root Causes & Error Analysis

### A. DuckDB Memory Limit & Native Threading Constraint (`_get_con`)
- **File & Line:** `src/data_access.py:43-48`
- **Mechanism:** `_get_con()` sets `PRAGMA memory_limit='4GB'` and `PRAGMA threads=4`. In some local Windows environments with limited RAM or locked DuckDB lock files, querying an 853,720-row parquet file (`stage5_inventory_plan_v2.parquet`) via `_execute()` can trigger memory allocation exceptions or file lock contention.
- **Swallowed Exception Behavior:** `load_inventory_plan()` is decorated with `@handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.ERROR, default_return=pd.DataFrame())`. If DuckDB throws an error or memory limit is exceeded, the decorator **silently catches the exception and returns an empty DataFrame (`pd.DataFrame()`)**.

### B. Silent Return on Empty DataFrame (`if df_plan.empty:`)
- **File & Line:** `app.py:1658-1659`
- **Mechanism:** If `load_inventory_plan()` returns an empty DataFrame (due to file path mismatch, missing parquet file, or caught DuckDB error), the code executes:
  ```python
  if df_plan.empty:
      st.warning("Inventory plan data not available.")
  ```
- **Symptom:** Only the page title (`st.title("Executive Dashboard")`) and sidebar render, while the entire main content block is bypassed because all dashboard code is nested inside `else:` (`if df_plan.empty: ... else: [all 800+ lines of dashboard content]`).

### C. Missing Parquet File or Incorrect Path Resolution
- **File & Line:** `src/config.py` & `src/data_access.py:95`
- **Mechanism:** `PLAN_PARQUET_V2` relies on `DATA_DIR / "stage5_inventory_plan_v2.parquet"`. If the file does not exist in the working directory `C:\Users\ismai\Documents\AI_Inventory_Intelligence\data\`, `path.exists()` evaluates to `False`, returning an empty DataFrame silently.

---

## 4. Evidence Supporting the Diagnosis
1. **Structural Nesting in `app.py`:** Lines 1612-1920 of the Executive Dashboard are entirely indented inside `else:` following `if df_plan.empty: st.warning(...)`. If `df_plan` is empty, **zero UI components, charts, or KPIs render in the main body**.
2. **Error Decorator Masking:** `@handle_errors` on `load_inventory_plan()` catches exceptions and returns `pd.DataFrame()`, converting runtime SQL/DuckDB errors into silent empty dataframes.
3. **M5 Column Dependency:** If the parquet schema lacks `id`, `d_num`, `sales_pred`, `safety_stock`, or `reorder_point`, downstream computations fail or return NaN/empty series.

---

## 5. Remaining Uncertainties
- Whether `stage5_inventory_plan_v2.parquet` is present and non-empty in the runtime environment's `data/` directory.
- Whether DuckDB memory allocation (`4GB`) exceeds available system RAM in the running container/session.

---

## 6. Smallest Proposed Fix
1. **Explicit Error Feedback:** Replace the silent `@handle_errors` default return or add an explicit `st.error(f"Failed to load inventory plan: {e}")` in `app.py` when `df_plan.empty` so the user sees the exact failure reason instead of a blank main area.
2. **File Existence Validation:** Add a clear warning banner showing the expected parquet file path if missing.
