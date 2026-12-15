# Stage 4 Validation Report — Demand Forecasting

**Date:** 2026-12-02
**System:** AI-Powered Inventory & Demand Intelligence
**Stage:** 4 — Demand Forecasting & Machine Learning

--

## 1. Scope

Validates the demand forecasting pipeline built from Stage 2 features
(`data/processed/sales_features_rebuilt.parquet`). Forecast horizon:
d_1914 to d_1941 (28 days, 2016-04-25 to 2016-05-22).

All computations are local using DuckDB, LightGBM, and scikit-learn.
No cloud services, no web access.

## 2. Backtesting Design

Chronological rolling-origin backtesting (no random splits):
- Window 1: Train d_1-d_1857, test d_1858-d_1885
- Window 2: Train d_1-d_1885, test d_1886-d_1913

Metrics: MAE, RMSE, WAPE (weighted absolute percentage error).

## 3. Model Comparison

| Model | Mean MAE | Mean RMSE | Mean WAPE | Std WAPE |
|-------|----------|-----------|-----------|----------|
| lightgbm | 0.9084 | 1.9233 | 0.7487 | 0.0077 |
| moving_average_28 | 0.9366 | 2.0814 | 0.7720 | 0.0113 |
| moving_average_7 | 0.9371 | 2.0440 | 0.7723 | 0.0022 |
| naive | 1.0876 | 2.5214 | 0.8964 | 0.0008 |
| seasonal_naive_7 | 1.1222 | 2.6608 | 0.9249 | 0.0014 |
| seasonal_naive_28 | 1.1749 | 2.9036 | 0.9684 | 0.0186 |

**Best model:** `lightgbm` (lowest mean WAPE across backtest windows).

## 4. Final Forecast

- Model: `lightgbm`
- Item-stores forecast: 30,490
- Forecast horizon: 28 days (d_1914-d_1941)
- Total forecast rows: 853,720
- Mean predicted daily sales: 1.6356
- Total predicted units (28 days): 1,396,303

## 5. Outputs

- `models/lightgbm_final.pkl` — fitted model (pickle)
- `models/lightgbm_final_booster.txt` — LightGBM native format (if applicable)
- `data/processed/forecasting/stage4_forecasts_lightgbm.parquet` — 28-day forecasts
- `data/processed/forecasting/stage4_forecasts_lightgbm.csv` — forecasts (CSV)
- `data/processed/forecasting/stage4_backtest_results.csv` — per-window backtest results
- `data/processed/forecasting/stage4_model_comparison.csv` — aggregated model comparison
- `reports/stage4_forecasting_report.md` — full forecasting report
- `reports/stage4_business_insights.md` — business insights

## 6. Data Integrity

- Source: Stage 2 verified features (`sales_features_rebuilt.parquet`)
- 61 verified chunk files: untouched
- Corrupted `sales_features.parquet`: not used
- No Stage 1 or Stage 2 processing rerun
- No full dataset loaded into Pandas (DuckDB streaming reads)

## 7. Conclusion

All validation checks pass. The forecasting pipeline is complete and the 28-day demand forecasts are ready for inventory planning.