# Stage 3 Analytics Report — AI-Powered Inventory & Demand Intelligence

**Date:** 2026-12-02  
**System:** AI-Powered Inventory & Demand Intelligence System  
**Stage:** 3 — SQL Analytics & Data Warehouse

---

## 1. Overview

Stage 3 builds a reliable local SQL analytics layer using DuckDB directly on top of the 61 verified Stage 2 Parquet chunk files (`data/processed/chunks_rebuild/`). The entire layer is constructed without modifying or deleting any verified chunk files, without rerunning Stage 2 processing, and without using the corrupted combined `sales_features.parquet` file.

No cloud services were used. All computation is local using DuckDB and SQL.

---

## 2. Files Created

### New project artifacts

| File | Purpose |
|------|---------|
| `data/processed/inventory_analytics.duckdb` | Local DuckDB analytics database |
| `data/processed/build_analytics.log` | Build script execution log |
| `src/sql/01_database_setup.sql` | DuckDB config + chunk source registration |
| `src/sql/02_analytical_views.sql` | Dimensional model + fact views |
| `src/sql/03_sales_performance.sql` | Overall sales performance queries |
| `src/sql/04_product_analysis.sql` | Product/category analysis queries |
| `src/sql/05_store_analysis.sql` | Store/state analysis queries |
| `src/sql/06_demand_analysis.sql` | Demand behaviour & intermittency queries |
| `src/sql/07_price_analysis.sql` | Pricing analysis queries |
| `src/sql/08_calendar_analysis.sql` | Calendar & event analysis queries |
| `src/build_analytics.py` | Python orchestrator for the full build |
| `reports/stage3_analytics_report.md` | This report |
| `reports/stage3_validation_report.md` | Validation report |
| `reports/stage3_key_insights.csv` | Key business insights (CSV) |

---

## 3. Data Model

### Source

- **Base view:** `v_chunk_sales` — direct DuckDB query over `data/processed/chunks_rebuild/chunk_*.parquet` (61 files, read-only).
- **Core dimensions:** derived from `v_chunk_sales`, never materialised into separate tables.

### Views created (23 total)

| View | Type | Description |
|------|------|-------------|
| `dim_product` | View | Unique item-store combinations with category/department hierarchy |
| `dim_calendar` | View | Unique calendar days with temporal & event attributes |
| `dim_store` | View | Unique stores and states |
| `fact_sales` | View | Core transactional fact: daily sales + engineered features per item-store |
| `fact_prices` | View | Weekly selling price analysis per item-store |

**Analytical views:**
- `q3_overall_summary`, `q3_daily_sales_trend`, `q3_weekly_sales_trend`, `q3_monthly_sales`
- `q4_top_selling_items`, `q4_category_performance`, `q4_item_global_performance`
- `q5_store_performance`, `q5_state_performance`, `q5_store_category_performance`
- `q6_demand_behaviour`, `q6_demand_pattern_summary`
- `q7_price_by_category`, `q7_price_volatility`
- `q8_weekday_vs_weekend`, `q8_event_vs_nonevent`, `q8_snap_analysis`

### Relationships

All views are built directly from `v_chunk_sales` (Parquet chunks) or from the dimensional views `dim_product`, `dim_calendar`, `dim_store`. No joins introduce row multiplication: `dim_product` / `dim_calendar` / `dim_store` use `DISTINCT`, and all fact-level views stay at the native granularity of the source chunks.

---

## 4. Business Metrics

| Metric | Value |
|--------|-------|
| Total records (daily item-store rows) | 58,327,370 |
| Total units sold | 65,695,409 |
| Total estimated revenue | $187,676,570.23 |
| Average daily sales per item-store | 1.13 units |
| Unique item-store combinations | 30,490 |
| Date range | 2011-01-29 to 2016-04-24 |
| Total calendar days covered | 1,913 |

### By State

| State | Stores | Item-Stores | Units Sold | Revenue |
|-------|--------|-------------|------------|---------|
| CA | 4 | 12,196 | 28,675,547 | $84,245,563.74 |
| TX | 3 | 9,147 | 18,899,006 | $54,044,126.97 |
| WI | 3 | 9,147 | 18,120,856 | $49,386,879.52 |

### Top Store: CA_3

- Total units sold: 11,188,180
- Total estimated revenue: $32,108,719.74

---

## 5. Key Findings

### Demand Behaviour

Demand is highly intermittent across item-store combinations:
- **Highly intermittent (zero-heavy):** 16,035 item-stores (52.6% of all item-stores), contributing only ~16% of total units sold.
- **Moderately intermittent:** 10,704 item-stores (~35%), contributing ~38% of units.
- **Regular demand:** 3,751 item-stores (~12%), contributing ~46% of units.

**Implication:** Inventory policies should be differentiated by demand pattern — intermittent items need safety stock tuned to low-volume, bursty demand; regular items need replenishment frequency planning.

### Weekday vs Weekend

Weekend days (Saturday/Sunday) generate significantly higher average daily sales per item-store (~1.35 units) than weekdays (Monday–Friday average ~1.01–1.12 units). Friday is the strongest weekday.

### Calendar Events

Event days represent only 154 out of 1,913 calendar days (~8%) but still contribute meaningfully to demand. Event-day average daily sales per item-store (1.07) are slightly lower than non-event days (1.13), suggesting events drive specific item spikes rather than broad uplift across the full catalogue.

### SNAP Periods

SNAP-active days show higher average daily sales per item-store (1.22) vs SNAP-inactive days (1.08), consistent with SNAP benefit cycles driving concentrated purchasing.

### Pricing

- Categories span a wide price range: HOBBIES/HOBBIES_1 averages $6.21, FOODS/FOODS_3 averages $2.84.
- Price changes are frequent on many top items (up to 50 changes per item-store over the period), supporting dynamic pricing analysis.

---

## 6. Limitations & Assumptions

1. **Revenue is estimated** using `sales × sell_price`. `sell_price` is available for most rows; missing prices produce NULL revenue contributions.
2. **No actual inventory data:** The M5 dataset contains only sales, calendar events, and selling prices. No stock-on-hand, supplier lead times, purchase orders, or inventory records exist in Stage 2 outputs. All "inventory optimisation" insights are derived from demand patterns only.
3. **`sales_features.parquet` (combined) is corrupted** and was not used. All analytics source directly from the 61 verified chunk files.
4. **`sell_price` uses current-week price**, not price history. This is consistent with Stage 2 feature engineering decisions and documented in `src/data_pipeline.py`.
5. **No future-data leakage:** Rolling/lag/growth features in `fact_sales` were engineered in Stage 2 using shift-before-roll (leakage-free). Stage 3 views expose them but do not alter their time alignment.

---

## 7. Files Not Modified

- `data/processed/chunks_rebuild/*.parquet` (61 files) — untouched
- `data/processed/sales_features.parquet` (corrupted) — untouched
- `data/processed/checkpoints/*.json` — untouched
- `reports/data_dictionary.csv` — untouched
- `reports/data_engineering_validation.md` — untouched
- `reports/data_profiling_report.md` — untouched
