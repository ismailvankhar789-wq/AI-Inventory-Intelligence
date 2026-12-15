# M5 Full Data Engineering - Final Validation Report
Generated: 2026-12-03 11:47:21

## 1. Parquet Readability
- File: C:\Users\ismai\Documents\AI_Inventory_Intelligence\data\processed\sales_features_rebuilt.parquet
- Row groups: 61
- Total rows (metadata): 58,327,370
- Columns: 43

## 2. Dimension Checks
- Total rows counted: 58,327,370 (expected 58,327,370) -> PASS
- Unique item-stores: 30,490 (expected 30,490) -> PASS
- Duplicate (id, d_num): NONE -> PASS
- Date range: 2011-01-29 00:00:00 to 2016-04-24 00:00:00 (expected 2011-01-29 to 2016-04-24)

## 3. Join Coverage
- Calendar join: missing dates = 0 (0.0000%) -> PASS
- Price join: missing prices = 12,299,413 (21.09%)
- Price coverage per item-store: mean=78.91%, median=91.95%, min=3.76%
- Item-stores with 0% price coverage: 0
- Item-stores with <50% price coverage: 5,267

## 4. Sales Distribution
- Zero sales: 39,777,094 (68.20%)
- Mean daily sales: 1.13

## 5. Missing Values (per column, >0 only)
- event_name_1: 53,631,910 (91.95%)
- event_name_2: 58,205,410 (99.79%)
- sell_price: 12,299,413 (21.09%)
- rolling_mean_7: 30,490 (0.05%)
- rolling_mean_28: 30,490 (0.05%)
- price_rolling_mean_4: 12,329,903 (21.14%)

## 6. Feature Leakage Check
- Recomputed rolling_mean_7 (shift-then-roll) matches stored values on 20 sampled item-stores (38,260 rows).
- Result: FAIL (leakage detected)

## 7. Overall
- Overall: FAIL