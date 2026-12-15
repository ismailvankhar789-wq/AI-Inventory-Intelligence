# M5 Feature Engineering Specification (FULL dataset)
Generated: 2026-12-03 11:45:39

## Time Alignment / Data Leakage
- All demand lag / rolling / growth / zero-frequency features use **shift-before-roll**:
  - sales_lag_k: sales shifted by k days (prior-only).
  - rolling_mean_7/28, rolling_std_7/28: computed on sales shifted by 1 day, then rolled over prior 7/28 days.
  - sales_growth: pct_change(7) computed on prior sales only.
  - zero_freq: expanding mean of is_zero shifted by 1 day (prior-only).
- This ensures the value at prediction date t uses only information strictly before t (sales up to t-1).

## Feature Groups
### Demand (prior-only, no leakage)
- rolling_mean_7 / rolling_mean_28: prior 7/28-day mean of sales
- rolling_std_7 / rolling_std_28: prior 7/28-day std of sales
- sales_growth: prior 7-day pct change
- is_zero: sales == 0 at current date
- zero_freq: expanding mean of prior is_zero
- sales_lag_1 / _7 / _28: sales shifted by 1/7/28 days
### Price (current week known at t; rolling uses prior weeks)
- price_change / price_pct_change: diff / pct_change of sell_price
- price_rolling_mean_4 / price_rolling_std_4: prior 4-week rolling stats on sell_price
### Calendar / SNAP
- is_weekend, is_month_start, is_month_end, quarter, has_event, snap (state-specific)
- event_name_1/2, event_type_1/2, snap_CA/TX/WI carried from calendar