"""
Inference-only forecasting test using saved Phase 2 Window 2 Global LightGBM model.

READ-ONLY with respect to existing artifacts: only reads models/data, writes a
new sample forecast file. Does NOT train, backtest, or process full dataset.
"""
import argparse
import gc
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import duckdb
import lightgbm as lgb

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from forecasting_data import (
    SOURCE_PARQUET, FEATURE_COLS, CATEGORICAL_FEATURES,
    LAST_D_NUM, FORECAST_HORIZON, FORECAST_START_D, FORECAST_END_D,
    get_con, get_all_ids, load_calendar_future, load_prices, get_price_lookup,
    sample_ids, SalesBuffer, generate_forecast_feature_row,
    build_forecast_features_df,
)
# load_id_attributes and load_initial_sales live in run_forecasting.py
from run_forecasting import load_id_attributes, load_initial_sales
from forecasting_models import load_model

log = logging.getLogger("run_inference")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ROOT = SRC_DIR.parent
MODELS_DIR = ROOT / "models"
FORECAST_DIR = ROOT / "data" / "processed" / "forecasting"
FORECAST_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH_PKL = MODELS_DIR / "global_lightgbm_window_2.pkl"
MODEL_PATH_BOOSTER = MODELS_DIR / "global_lightgbm_window_2_booster.txt"
# Output paths are resolved dynamically by _output_paths(full) to keep sample and
# full-run artifacts separate. Module-level constants removed.
N_SAMPLE = 100
HORIZON = FORECAST_HORIZON


def _output_paths(full: bool):
    if full:
        return (FORECAST_DIR / "stage4_forecasts_global_lightgbm_window2.parquet",
                FORECAST_DIR / "stage4_forecasts_global_lightgbm_window2.csv")
    return (FORECAST_DIR / "inference_sample_100_window2.parquet",
            FORECAST_DIR / "inference_sample_100_window2.csv")


def main():
    parser = argparse.ArgumentParser(description="Inference-only forecast using saved Window 2 Global LightGBM.")
    parser.add_argument("--full", action="store_true",
                        help="Run full forecast across all 30,490 item-store IDs (default: 100-ID sample).")
    args = parser.parse_args()

    full_run = bool(args.full)
    sample_out, sample_out_csv = _output_paths(full_run)

    t0 = time.time()
    log.info("=" * 60)
    if full_run:
        log.info("Inference-only FULL forecast — Window 2 Global LightGBM (all item-stores)")
    else:
        log.info("Inference-only sample test — Window 2 Global LightGBM (100 IDs)")
    log.info("=" * 60)
    log.info("Mode: %s", "FULL (30,490 ids)" if full_run else "SAMPLE (100 ids)")
    log.info("Outputs: %s , %s", sample_out, sample_out_csv)

    # --- Load model ---
    log.info("Loading saved model: %s", MODEL_PATH_PKL)
    trainer = load_model("global_lightgbm_window_2")
    booster = getattr(trainer, "model", None)
    best_iter = getattr(trainer, "best_iteration", None)
    if booster is None:
        log.info("Falling back to native booster file: %s", MODEL_PATH_BOOSTER)
        booster = lgb.Booster(model_file=str(MODEL_PATH_BOOSTER))
        best_iter = booster.best_iteration
    log.info("Model loaded. best_iteration=%s, booster feature count=%d",
             best_iter, len(booster.feature_name()))
    log.info("Booster feature names: %s", booster.feature_name())

    # --- Feature compatibility check ---
    booster_features = list(booster.feature_name())
    if booster_features != FEATURE_COLS:
        missing = [f for f in FEATURE_COLS if f not in booster_features]
        extra = [f for f in booster_features if f not in FEATURE_COLS]
        log.error("FEATURE MISMATCH. missing=%s extra=%s", missing, extra)
        raise RuntimeError("Feature mismatch between FEATURE_COLS and booster.")
    log.info("VERIFIED: FEATURE_COLS exactly match booster feature names/order.")

    # --- Data inputs (sampled, limited) ---
    con = get_con()
    try:
        if full_run:
            all_ids = get_all_ids(con)
            log.info("FULL MODE: selected %d item-store ids (all)", len(all_ids))
        else:
            all_ids = sample_ids(con, n=N_SAMPLE, seed=42)
            if len(all_ids) < N_SAMPLE:
                existing = set(all_ids)
                remaining = [i for i in get_all_ids(con) if i not in existing]
                import random
                random.seed(42)
                random.shuffle(remaining)
                all_ids = all_ids + remaining[:N_SAMPLE - len(all_ids)]
            all_ids = list(dict.fromkeys(all_ids))[:N_SAMPLE]
            log.info("SAMPLE MODE: selected %d item-store ids", len(all_ids))
            assert len(all_ids) == N_SAMPLE, f"Expected {N_SAMPLE} ids, got {len(all_ids)}"

        id_attributes = load_id_attributes(con, all_ids)
        initial_sales = load_initial_sales(con, all_ids, window_days=28)
        calendar_future = load_calendar_future()
        prices = load_prices()
        price_lookup = get_price_lookup(prices)
        del prices
        gc.collect()
    finally:
        con.close()

    # --- Recursive forecast (adapted predict call) ---
    log.info("Starting 28-day recursive forecast for %d ids", len(all_ids))
    buffer = None
    from forecasting_data import SalesBuffer
    buffer = SalesBuffer(all_ids, initial_sales)

    cal_by_day = {}
    for d_num in range(FORECAST_START_D, FORECAST_END_D + 1):
        row = calendar_future[calendar_future['d_num'] == d_num]
        if len(row) == 0:
            log.warning("No calendar row for d_%d, skipping.", d_num)
            continue
        cal_by_day[d_num] = row.iloc[0]

    rows = []
    for day_offset in range(HORIZON):
        d_num = FORECAST_START_D + day_offset
        if d_num not in cal_by_day:
            continue
        cal_row = cal_by_day[d_num]

        feature_rows = []
        for id_ in all_ids:
            attrs = id_attributes.get(id_, {})
            feat_row = generate_forecast_feature_row(
                id_, buffer, cal_row, price_lookup,
                attrs.get('item_id', ''), attrs.get('store_id', ''),
                attrs.get('cat_id', ''), attrs.get('dept_id', ''),
                {},
            )
            feature_rows.append(feat_row)

        feat_df = build_forecast_features_df(feature_rows)
        # Ensure exact column order
        X = feat_df[FEATURE_COLS].copy()
        for c in CATEGORICAL_FEATURES:
            X[c] = X[c].astype('category')

        y_pred = booster.predict(X, num_iteration=best_iter)
        y_pred = np.asarray(y_pred, dtype=float)
        y_pred = np.maximum(y_pred, 0.0)

        # Validate predictions
        if np.isnan(y_pred).any() or np.isinf(y_pred).any():
            log.error("NaN/Inf in predictions on day %d", day_offset + 1)
            raise RuntimeError("Invalid predictions.")
        if (y_pred < 0).any():
            log.error("Negative predictions on day %d", day_offset + 1)
            raise RuntimeError("Negative predictions.")

        for i, id_ in enumerate(all_ids):
            attrs = id_attributes.get(id_, {})
            rows.append({
                'id': id_,
                'item_id': attrs.get('item_id', ''),
                'store_id': attrs.get('store_id', ''),
                'cat_id': attrs.get('cat_id', ''),
                'dept_id': attrs.get('dept_id', ''),
                'd_num': d_num,
                'date': cal_row['date'],
                'sales_pred': float(y_pred[i]),
                'model': 'global_lightgbm_window_2',
            })

        for i, id_ in enumerate(all_ids):
            buffer.push(id_, float(y_pred[i]))

        if (day_offset + 1) % 7 == 0 or day_offset == HORIZON - 1:
            log.info("  Day %d/%d complete for %d ids", day_offset + 1, HORIZON, len(all_ids))

    forecast_df = pd.DataFrame(rows)
    log.info("Forecast rows: %d", len(forecast_df))

    # --- Save (new filenames only; never overwrite sample or model artifacts) ---
    forecast_df.to_parquet(sample_out, index=False)
    forecast_df.to_csv(sample_out_csv, index=False)
    log.info("Saved: %s", sample_out)
    log.info("Saved: %s", sample_out_csv)

    # --- Summary ---
    elapsed = time.time() - t0
    log.info("=" * 60)
    log.info("Sample forecast complete")
    log.info("Unique ids: %d", forecast_df['id'].nunique())
    expected_rows = (len(all_ids) * HORIZON) if full_run else (N_SAMPLE * HORIZON)
    log.info("Rows: %d (expected %d)", len(forecast_df), expected_rows)
    log.info("NaN preds: %d", int(forecast_df['sales_pred'].isna().sum()))
    log.info("Neg preds: %d", int((forecast_df['sales_pred'] < 0).sum()))
    log.info("Min/Max/Mean pred: %.4f / %.4f / %.4f",
             forecast_df['sales_pred'].min(), forecast_df['sales_pred'].max(),
             forecast_df['sales_pred'].mean())
    log.info("Runtime: %.1f seconds", elapsed)
    log.info("=" * 60)


if __name__ == "__main__":
    main()
