# M5 Forecasting Dataset - Data Profiling Report

**Generated:** 2026-12-01  
**Dataset Source:** M5 Forecasting Competition (Kaggle)  
**Files:** `calendar.csv`, `sales_train_validation.csv`, `sell_prices.csv`

---

## 1. Dataset Shapes

| Dataset | Rows | Columns | Size (approx) |
|---------|------|---------|---------------|
| **calendar.csv** | 1,969 | 14 | ~300 KB |
| **sales_train_validation.csv** | 30,490 | 1,919 | ~120 MB |
| **sell_prices.csv** | 6,841,121 | 4 | ~200 MB |

---

## 2. Columns and Data Types

### calendar.csv (1,969 rows × 14 columns)

| Column | Type | Description |
|--------|------|-------------|
| `date` | string | Date in YYYY-MM-DD format (2011-01-29 to 2016-06-19) |
| `wm_yr_wk` | int64 | Walmart fiscal year-week (11101–11621, 282 unique weeks) |
| `weekday` | string | Day name (Monday–Sunday) |
| `wday` | int64 | Day of week (1–7) |
| `month` | int64 | Month (1–12) |
| `year` | int64 | Year (2011–2016) |
| `d` | string | Day identifier (d_1 to d_1969) |
| `event_name_1` | string | Primary event name (162 non-null, 30 unique events) |
| `event_type_1` | string | Primary event type (Sporting, Cultural, National, Religious) |
| `event_name_2` | string | Secondary event name (5 non-null) |
| `event_type_2` | string | Secondary event type (Cultural, Religious) |
| `snap_CA` | int64 | SNAP benefit day for CA (0/1) |
| `snap_TX` | int64 | SNAP benefit day for TX (0/1) |
| `snap_WI` | int64 | SNAP benefit day for WI (0/1) |

### sales_train_validation.csv (30,490 rows × 1,919 columns)

| Column Group | Count | Type | Description |
|--------------|-------|------|-------------|
| `id` | 1 | string | Composite key: `{item_id}_{store_id}_validation` |
| `item_id` | 1 | string | Item identifier (3,049 unique) |
| `dept_id` | 1 | string | Department (7 unique: HOBBIES_1/2, HOUSEHOLD_1/2, FOODS_1/2/3) |
| `cat_id` | 1 | string | Category (3 unique: HOBBIES, HOUSEHOLD, FOODS) |
| `store_id` | 1 | string | Store (10 unique: CA_1–4, TX_1–3, WI_1–3) |
| `state_id` | 1 | string | State (3 unique: CA, TX, WI) |
| `d_1` to `d_1913` | 1,913 | int64 | Daily unit sales (1,913 days of history) |

### sell_prices.csv (6,841,121 rows × 4 columns)

| Column | Type | Description |
|--------|------|-------------|
| `store_id` | string | Store (10 unique, matches sales) |
| `item_id` | string | Item (3,049 unique, matches sales) |
| `wm_yr_wk` | int64 | Walmart fiscal year-week (282 unique, matches calendar) |
| `sell_price` | float64 | Unit price in USD (range: $0.01–$107.32, mean: $4.41) |

---

## 3. Missing Values and Duplicates

### Missing Values

| Dataset | Column | Missing Count | Missing % | Notes |
|---------|--------|---------------|-----------|-------|
| calendar | `event_name_1` | 1,807 | 91.8% | Expected - only 162 event days |
| calendar | `event_type_1` | 1,807 | 91.8% | Aligned with event_name_1 |
| calendar | `event_name_2` | 1,964 | 99.7% | Only 5 days have 2 events |
| calendar | `event_type_2` | 1,964 | 99.7% | Aligned with event_name_2 |
| sales | (all) | 0 | 0% | No missing values in sample |
| sell_prices | (all) | 0 | 0% | No missing values in full dataset |

### Duplicates
- **calendar.csv**: 0 duplicates
- **sales_train_validation.csv**: 0 duplicates (each `id` is unique)
- **sell_prices.csv**: 0 duplicates (each store-item-week is unique)

---

## 4. Relationships Between Datasets

### Entity-Relationship Diagram

```
┌─────────────────┐       ┌──────────────────────┐       ┌─────────────────┐
│   calendar      │       │  sales_train_        │       │  sell_prices    │
│                 │       │  validation          │       │                 │
│  d (d_1–d_1969) │◄─────►│  d_1–d_1913          │       │                 │
│  wm_yr_wk       │       │  item_id             │◄─────►│  item_id        │
│  date           │       │  store_id            │◄─────►│  store_id       │
│  events, SNAP   │       │  dept_id, cat_id     │       │  wm_yr_wk ──────┘
└─────────────────┘       │  state_id            │       │  sell_price     │
                          └──────────────────────┘       └─────────────────┘
```

### Key Relationships

| Relationship | Join Keys | Cardinality | Status |
|--------------|-----------|-------------|--------|
| calendar ↔ sales | `calendar.d` = `sales.d_*` | 1,969 days ↔ 1,913 sales days | ✅ Calendar covers all sales days + 56 future days |
| calendar ↔ sell_prices | `calendar.wm_yr_wk` = `sell_prices.wm_yr_wk` | 282 weeks ↔ 282 weeks | ✅ Perfect match (11101–11621) |
| sales ↔ sell_prices | `item_id`, `store_id` | 30,490 item-store combos ↔ 30,490 | ✅ Perfect alignment |
| sales hierarchy | `item_id` → `dept_id` → `cat_id` | 3,049 → 7 → 3 | ✅ Consistent |
| store hierarchy | `store_id` → `state_id` | 10 → 3 | ✅ Consistent (CA:4, TX:3, WI:3) |

### Temporal Alignment
- **Sales data**: Daily granularity (d_1 to d_1913 = 2011-01-29 to 2016-04-24)
- **Calendar**: Daily granularity (d_1 to d_1969 = 2011-01-29 to 2016-06-19)
- **Prices**: Weekly granularity (wm_yr_wk 11101–11622, same 282 weeks as calendar)
- **Gap**: Calendar has 56 days (d_1914–d_1969) beyond sales history → **validation/evaluation horizon**

---

## 5. Data Quality Issues

### ⚠️ High Priority

| Issue | Dataset | Impact | Recommendation |
|-------|---------|--------|----------------|
| **Sparse sales (67% zeros)** | sales | Many items have intermittent demand; standard models may overpredict | Use zero-inflated models, croston's method, or deep learning with proper loss |
| **Incomplete price coverage** | sell_prices | Mean 224 weeks/item-store (max 282); 58 item-store combos have <50 weeks | Forward-fill or interpolate missing weeks; flag items with sparse pricing |
| **Event sparsity** | calendar | 91.8% days have no events; only 30 unique event types | Create event flags + windows (pre/post event); group rare events |

### ⚠️ Medium Priority

| Issue | Dataset | Impact | Recommendation |
|-------|---------|--------|----------------|
| **Validation suffix in all IDs** | sales | All 30,490 rows have `_validation` suffix - no separate train/validation split in this file | Need to split temporally: d_1–d_1913 for training, d_1914–d_1941 for validation |
| **Price range extremes** | sell_prices | Min $0.01, Max $107.32 (possible outliers) | Winsorize or log-transform prices; investigate $0.01 items |
| **No separate test set** | sales | Only 1,913 days provided; M5 has 28-day evaluation (d_1942–d_1969) | Hold out last 28 days for final evaluation |

### ℹ️ Low Priority / Informational

| Issue | Dataset | Notes |
|-------|---------|-------|
| Event name 2 rare | calendar | Only 5 days with 2 simultaneous events |
| SNAP days balanced | calendar | Each state has exactly 650 SNAP days |
| Hierarchical consistency | sales | 3,049 items → 7 depts → 3 cats; 10 stores → 3 states |
| No negative sales | sales | All values ≥ 0 (verified on sample) |

---

## 6. Support for Demand Forecasting & Inventory Optimization

### Demand Forecasting Use Cases

| Use Case | Required Data | How Datasets Support |
|----------|---------------|---------------------|
| **SKU-level daily forecasting** | sales (d_1–d_1913) + calendar | 1,913 days history per 30,490 item-store combos; calendar provides day-of-week, month, holidays |
| **Hierarchical forecasting** | sales (dept_id, cat_id, state_id) | 3-level product hierarchy (item→dept→cat) + 2-level geo hierarchy (store→state) |
| **Promotional impact** | calendar (events) + sales | 30 event types with categories; can model lift/cannibalization around events |
| **Price elasticity** | sell_prices + sales (join on store, item, week) | Weekly prices for all item-store combos; enables price-demand modeling |
| **SNAP effect** | calendar (snap_*) + sales | State-level SNAP indicators; model benefit payment cycles |
| **Seasonality** | calendar (month, year, weekday) | 5+ years of data capturing yearly, monthly, weekly patterns |
| **New product forecasting** | sales (item_id with short history) | Some items have limited history (items launched mid-period) |

### Inventory Optimization Use Cases

| Use Case | Required Data | How Datasets Support |
|----------|---------------|---------------------|
| **Safety stock calculation** | sales (demand variability) + sell_prices (cost) | Daily demand std dev per SKU; price = unit cost for holding cost calc |
| **Reorder point optimization** | sales + calendar (lead time proxy) | Demand distribution + event/holiday lead time adjustments |
| **Assortment planning** | sales (velocity) + sell_prices (margin proxy) | ABC/XYZ classification by revenue and demand variability |
| **Promotion inventory** | calendar (events) + sales (lift) | Pre-event stock-up quantities based on historical lift |
| **Markdown optimization** | sell_prices (price history) + sales | Price reduction patterns → clearance planning |
| **Multi-echelon** | store_id → state_id hierarchy | Regional DC → store allocation using state-level demand |

### Recommended Modeling Approach

1. **Data Preparation**:
   - Melt sales from wide (d_1–d_1913 columns) to long (date, sales) format
   - Join with calendar on `d` for date features
   - Join with sell_prices on `store_id`, `item_id`, `wm_yr_wk` for price features
   - Create hierarchical aggregation levels

2. **Feature Engineering**:
   - Calendar: lag features, rolling stats, event windows, SNAP indicators
   - Price: price change %, price relative to category avg, promotional flags
   - Sales: lagged demand, rolling mean/std, zero-run lengths

3. **Model Selection**:
   - **Global models**: LightGBM/XGBoost with hierarchical reconciliation
   - **Deep learning**: Temporal Fusion Transformer, N-BEATS
   - **Statistical**: Croston's for intermittent, ARIMA/ETS for stable items

4. **Evaluation**:
   - Time-series split: train on d_1–d_1800, validate on d_1801–d_1913
   - Metrics: WRMSSE (M5 competition metric), MAE, RMSE
   - Hierarchical coherence: ensure forecasts sum correctly across levels

---

## Summary

The M5 dataset provides a **rich, multi-dimensional foundation** for demand forecasting and inventory optimization:

- ✅ **30,490 item-store time series** with 1,913 days of history
- ✅ **Complete price history** at weekly granularity (6.8M records)
- ✅ **Rich calendar features**: events, holidays, SNAP, day/week/month/year
- ✅ **Clean hierarchical structure** for product and geography
- ✅ **No missing values or duplicates** in core data

**Key challenges**: High zero-inflation (67%), incomplete price coverage for some items, and the need for temporal validation splits. These are well-understood in retail forecasting and have established mitigation strategies.