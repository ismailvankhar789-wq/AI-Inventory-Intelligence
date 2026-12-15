"""
Stage 4: Forecasting Evaluation
AI-Powered Inventory & Demand Intelligence System

Chronological rolling-origin backtesting with MAE/RMSE/WAPE metrics,
and model comparison across backtest windows.
"""

import gc
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import duckdb
from forecasting_data import (
    SOURCE_PARQUET, FEATURE_COLS, ID_COLS, TARGET_COL,
    LAST_D_NUM, FORECAST_HORIZON, FORECAST_START_D, FORECAST_END_D,
    get_con, load_training_data, prepare_backtest_windows,
)
from forecasting_models import get_all_models, evaluate_predictions, wape, save_model, save_lightgbm_native
from forecasting_data import CATEGORICAL_FEATURES

log = logging.getLogger("forecasting_evaluation")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


# ----------------------------------------------------------------------------
# Per-window backtest
# ----------------------------------------------------------------------------
def run_backtest_window(window: dict, id_batch: Optional[List[str]] = None,
                        max_train_rows: Optional[int] = None) -> List[Dict]:
    """
    Run backtesting for a single rolling-origin window.

    Trains each model on [train_start, train_end] and evaluates on
    [test_start, test_end] using 1-day-ahead forecasting.

    Parameters
    ----------
    window : dict
        Backtest window definition from prepare_backtest_windows().
    id_batch : list of str, optional
        Subset of item-stores to evaluate (for memory management).
    max_train_rows : int, optional
        Max training rows to load (subsample most recent dates if exceeded).

    Returns
    -------
    list of dict
        One dict per model with: window_label, model_name, MAE, RMSE, WAPE,
        n_predictions, n_zero_actuals.
    """
    train_start = window['train_start']
    train_end = window['train_end']
    test_start = window['test_start']
    test_end = window['test_end']
    label = window['label']

    log.info("Backtest window '%s': train d_%d-d_%d, test d_%d-d_%d",
             label, train_start, train_end, test_start, test_end)

    # Load training data
    train_df = load_training_data(duckdb.connect(), train_start, train_end, id_batch=id_batch)
    if train_df.empty:
        log.warning("Window %s: empty training data.", label)
        return []

    # Cap training rows for memory safety: keep most recent dates
    if max_train_rows is not None and len(train_df) > max_train_rows:
        # Sort by d_num desc, take the most recent max_train_rows rows
        train_df = train_df.sort_values('d_num', ascending=False).head(max_train_rows)
        train_df = train_df.sort_values(['id', 'd_num'])
        log.info("Window %s: capped training to %d rows (most recent dates).", label, len(train_df))

    # Load test data
    test_df = load_training_data(duckdb.connect(), test_start, test_end, id_batch=id_batch)
    if test_df.empty:
        log.warning("Window %s: empty test data.", label)
        return []

    n_test = len(test_df)
    n_zero_actuals = int((test_df[TARGET_COL] == 0).sum())
    log.info("Window %s: %d test rows, %d zero actuals (%.1f%%)",
             label, n_test, n_zero_actuals, 100.0 * n_zero_actuals / n_test if n_test else 0)

    results = []
    models = get_all_models()

    for model_name, model in models.items():
        try:
            # Fit
            if model_name == 'lightgbm':
                model.fit(train_df, FEATURE_COLS, CATEGORICAL_FEATURES)
            else:
                model.fit(train_df, FEATURE_COLS)

            # Predict on test
            X_test = test_df[FEATURE_COLS].copy()
            y_pred = model.predict(X_test)
            y_true = test_df[TARGET_COL].values

            metrics = evaluate_predictions(y_true, y_pred)

            results.append({
                'window_label': label,
                'model_name': model_name,
                'MAE': metrics['MAE'],
                'RMSE': metrics['RMSE'],
                'WAPE': metrics['WAPE'],
                'n_predictions': n_test,
                'n_zero_actuals': n_zero_actuals,
            })

            log.info("Window %s | %s | MAE=%.4f RMSE=%.4f WAPE=%.4f",
                     label, model_name, metrics['MAE'], metrics['RMSE'], metrics['WAPE'])

            # Clean up LightGBM model to free memory
            if model_name == 'lightgbm':
                del model

        except Exception as exc:
            log.error("Window %s | %s failed: %s", label, model_name, exc)
            results.append({
                'window_label': label,
                'model_name': model_name,
                'MAE': np.nan, 'RMSE': np.nan, 'WAPE': np.nan,
                'n_predictions': n_test, 'n_zero_actuals': n_zero_actuals,
                'error': str(exc),
            })

    del train_df, test_df
    gc.collect()

    return results


# ----------------------------------------------------------------------------
# Full rolling-origin backtest across all windows
# ----------------------------------------------------------------------------
def run_rolling_origin_backtest(id_batch: Optional[List[str]] = None,
                                max_train_rows: Optional[int] = 2_000_000,
                                save_models: bool = True) -> pd.DataFrame:
    """
    Run chronological rolling-origin backtesting across all windows.

    Parameters
    ----------
    id_batch : list of str, optional
        Subset of item-stores for memory-efficient evaluation.
    max_train_rows : int, optional
        Max training rows per window (most recent dates kept).
    save_models : bool
        Whether to save the best-performing model from each window.

    Returns
    -------
    pd.DataFrame
        Backtest results with one row per (window, model).
    """
    windows = prepare_backtest_windows()
    all_results = []

    for window in windows:
        res = run_backtest_window(window, id_batch=id_batch, max_train_rows=max_train_rows)
        all_results.extend(res)

    results_df = pd.DataFrame(all_results)
    if not results_df.empty:
        results_df = results_df.sort_values(['window_label', 'WAPE']).reset_index(drop=True)

    log.info("Rolling-origin backtest complete. %d model-window results.", len(results_df))
    return results_df


# ----------------------------------------------------------------------------
# Aggregate results across windows
# ----------------------------------------------------------------------------
def aggregate_results(results_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate backtest results across windows by model.

    Returns mean MAE/RMSE/WAPE per model, ranked by mean WAPE.
    """
    if results_df.empty:
        return results_df

    agg = results_df.groupby('model_name').agg(
        mean_MAE=('MAE', 'mean'),
        mean_RMSE=('RMSE', 'mean'),
        mean_WAPE=('WAPE', 'mean'),
        std_WAPE=('WAPE', 'std'),
        n_windows=('window_label', 'count'),
    ).reset_index().sort_values('mean_WAPE').reset_index(drop=True)

    return agg


# ----------------------------------------------------------------------------
# Select best model
# ----------------------------------------------------------------------------
def select_best_model(results_df: pd.DataFrame) -> str:
    """Select the best model name by mean WAPE across windows."""
    agg = aggregate_results(results_df)
    if agg.empty:
        return 'naive'
    return agg.iloc[0]['model_name']
