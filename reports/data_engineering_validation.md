# M5 Data Engineering Validation Report (FULL dataset)
Generated: 2026-12-03 11:45:39

## Dataset Overview
- **Total rows**: 58,327,370
- **Unique item-stores**: 30,490
- **Date range**: 2011-01-29 00:00:00 to 2016-04-24 00:00:00
- **Columns**: 43
- **Duplicate (id, d_num) rows**: 0

## Join Quality
- Calendar join success: 100.00% (missing=0)
- Price join success: 78.91% (missing=12,299,413)
- Price coverage (mean per item-store): 78.91%
- Item-stores with <50% price coverage: 5,267

## Sales Distribution
- Zero sales: 68.20%
- Mean daily sales: 1.13
- Median daily sales: 0.00
- Max daily sales: 294

## Missing Values (columns with >0 missing)
- event_name_1: 53,631,910 (91.95%)
- event_name_2: 58,205,410 (99.79%)
- sell_price: 12,299,413 (21.09%)
- rolling_mean_7: 30,490 (0.05%)
- rolling_mean_28: 30,490 (0.05%)
- price_rolling_mean_4: 12,329,903 (21.14%)
