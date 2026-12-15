"""
Phase 2: Global & Aggregated Forecasting Models Training & Backtesting
AI-Powered Inventory & Demand Intelligence System

Trains:
1. Global LightGBM model (batched, all 30,490 item-stores) - Approach A
2. Quantile LightGBM models (P10, P50, P90) - Approach A
3. Direct Aggregated LightGBM models for L1, L2, L4 - Approach B
4. Classical baselines (Naive, Seasonal Naive, MA, ETS, Croston)

Runs chronological backtesting on identical periods for all approaches.
"""

import argparse
import gc
import logging
import pickle
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

from forecasting_data import (
    get_con,
    FEATURE_COLS,
    CATEGORICAL_FEATURES,
    TARGET_COL,
    ID_COLS,
    LAST_D_NUM,
    FORECAST_START_D,
    FORECAST_END_D,
    AGG_L1_PATH,
    AGG_L2_PATH,
    AGG_NAT_DEPT_PATH,
    AGG_NAT_CAT_PATH,
    AGG_STORE_WIDE_PATH,
    load_l1_history,
    load_l2_history,
    load_national_dept_history,
    load_national_cat_history,
    load_store_wide_history,
    build_aggregated_features,
    prepare_aggregated_training_data,
    load_aggregated_calendar_features,
    prepare_backtest_windows,
    prepare_multi_horizon_backtest_windows,
    load_backtest_data,
    load_aggregated_backtest_data,
    HORIZONS,
    AGG_FEATURE_COLS,
    AGG_CATEGORICAL_FEATURES,
)
from forecasting_models import (
    NaiveModel,
    SeasonalNaiveModel,
    MovingAverageModel,
    ETSModel,
    CrostonModel,
    LightGBMModel,
    QuantileLightGBMModel,
    GlobalLightGBMTrainer,
    AggregatedLightGBMModel,
    AggregatedQuantileLightGBMModel,
    bottom_up_aggregate,
    save_model,
    save_lightgbm_native,
    save_quantile_lightgbm_native,
    save_aggregated_lightgbm_native,
    load_model,
    evaluate_predictions,
    wape,
)
from checkpoint_manager import (
    CHECKPOINT_DIR,
    save_checkpoint,
    load_checkpoint,
    validate_checkpoint,
    checkpoint_model_path,
    clear_checkpoint,
    config_hash,
)

warnings.filterwarnings("ignore", category=UserWarning, module="lightgbm")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
log = logging.getLogger("phase2_training")

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
FORECAST_DIR = ROOT / "data" / "processed" / "forecasting"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
FORECAST_DIR.mkdir(parents=True, exist_ok=True)

# Training configuration
TRAIN_WINDOWS = {
    'window_1': {'train_start': 1, 'train_end': 1857, 'val_frac': 0.1},
    'window_2': {'train_start': 1, 'train_end': 1885, 'val_frac': 0.1},
}

# Sample sizes for training (to fit in memory)
# Reduced for faster development testing
SAMPLE_SIZES = {
    'window_1': 200,   # Sample item-stores for Window 1
    'window_2': 200,   # Sample item-stores for Window 2
}


def train_global_lightgbm(window_label: str, sample_n: int = 500, resume: bool = False) -> GlobalLightGBMTrainer:
    """Train the global LightGBM model using batched training."""
    log.info("=" * 60)
    log.info(f"Training Global LightGBM - {window_label}")
    log.info("=" * 60)

    config = TRAIN_WINDOWS[window_label]
    con = get_con()

    # Get sample of IDs for this window
    all_ids_sql = f"""
        SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
        WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
    """
    all_ids = [row[0] for row in con.execute(all_ids_sql).fetchall()]
    log.info(f"Total available IDs in window: {len(all_ids)}")

    # Stratified sample
    if len(all_ids) > sample_n:
        # Get store_id and cat_id for stratification
        id_info_sql = f"""
            SELECT DISTINCT id, store_id, cat_id
            FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
            AND id IN ({','.join(f"'{i}'" for i in all_ids)})
        """
        id_df = con.execute(id_info_sql).fetchdf()
        n_groups = id_df['store_id'].nunique() * id_df['cat_id'].nunique()
        per_group = max(1, sample_n // n_groups)

        sampled = id_df.groupby(['store_id', 'cat_id'], group_keys=False).apply(
            lambda g: g.sample(n=min(len(g), per_group), random_state=42)
        )
        sampled_ids = sampled['id'].tolist()[:sample_n]
    else:
        sampled_ids = all_ids

    log.info(f"Sampled {len(sampled_ids)} IDs for training")

    trainer = GlobalLightGBMTrainer(
        feature_cols=FEATURE_COLS,
        categorical_cols=CATEGORICAL_FEATURES,
        chunk_days=15,
        max_rows_per_chunk=200_000,
        random_state=42,
    )

    # Resume logic
    resume_chunk_count = 0
    init_model_path = None
    expected = {
        "window_label": window_label,
        "config_hash": config_hash(
            15, 200_000, 150, 20,
            config['train_start'], config['train_end'], config['val_frac'],
        ),
        "chunk_days": 15,
        "max_rows_per_chunk": 200_000,
    }
    if resume:
        ckpt = load_checkpoint()
        ok, msg = validate_checkpoint(ckpt, expected)
        if ok:
            resume_chunk_count = int(ckpt.get("chunks_completed", 0))
            init_model_path = str(checkpoint_model_path())
            log.info("Resuming from chunk %d: %s", resume_chunk_count, msg)
        else:
            log.warning("Checkpoint invalid for resume (%s); starting fresh.", msg)
            clear_checkpoint()
            resume_chunk_count = 0
            init_model_path = None

    def _ckpt_cb(chunk_num, chunk_start, chunk_end, cumulative_rows, unique_ids, booster_path):
        meta = {
            "window_label": window_label,
            "config_hash": expected["config_hash"],
            "chunk_days": 15,
            "max_rows_per_chunk": 200_000,
            "num_boost_round": 150,
            "early_stopping_rounds": 20,
            "train_start": config['train_start'],
            "train_end": config['train_end'],
            "val_frac": config['val_frac'],
            "chunks_completed": chunk_num,
            "last_chunk_start": chunk_start,
            "last_chunk_end": chunk_end,
            "cumulative_rows": cumulative_rows,
            "unique_ids": unique_ids,
            "status": "chunk_complete",
        }
        save_checkpoint(meta, Path(booster_path) if booster_path else None)
        log.info("  Checkpoint saved after chunk %d", chunk_num)

    trainer.fit(
        con,
        train_start_d=config['train_start'],
        train_end_d=config['train_end'],
        num_boost_round=150,
        early_stopping_rounds=20,
        val_frac=config['val_frac'],
        resume_chunk_count=resume_chunk_count,
        init_model_path=init_model_path,
        checkpoint_callback=_ckpt_cb,
    )

    con.close()

    # Save model
    save_model(trainer, f"global_lightgbm_{window_label}")
    save_lightgbm_native(trainer, f"global_lightgbm_{window_label}")

    # Save coverage report
    coverage = trainer.get_coverage_report()
    log.info(f"Training coverage: {coverage}")

    return trainer


def train_quantile_lightgbm(window_label: str, sample_n: int = 500) -> QuantileLightGBMModel:
    """Train quantile LightGBM models (P10, P50, P90)."""
    log.info("=" * 60)
    log.info(f"Training Quantile LightGBM - {window_label}")
    log.info("=" * 60)

    config = TRAIN_WINDOWS[window_label]
    con = get_con()

    # Get sample of IDs (same as global for fair comparison)
    all_ids_sql = f"""
        SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
        WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
    """
    all_ids = [row[0] for row in con.execute(all_ids_sql).fetchall()]

    if len(all_ids) > sample_n:
        id_info_sql = f"""
            SELECT DISTINCT id, store_id, cat_id
            FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
            AND id IN ({','.join(f"'{i}'" for i in all_ids)})
        """
        id_df = con.execute(id_info_sql).fetchdf()
        n_groups = id_df['store_id'].nunique() * id_df['cat_id'].nunique()
        per_group = max(1, sample_n // n_groups)

        sampled = id_df.groupby(['store_id', 'cat_id'], group_keys=False).apply(
            lambda g: g.sample(n=min(len(g), per_group), random_state=42)
        )
        sampled_ids = sampled['id'].tolist()[:sample_n]
    else:
        sampled_ids = all_ids

    log.info(f"Sampled {len(sampled_ids)} IDs for quantile training")

    # Load training data for sampled IDs
    train_df = load_backtest_data(
        con,
        {'train_start': config['train_start'], 'train_end': config['train_end'],
         'test_start': config['train_end']+1, 'test_end': config['train_end']+28},
        id_batch=sampled_ids
    )[0]

    log.info(f"Loaded {len(train_df)} training rows")

    # Train quantile model
    quantile_model = QuantileLightGBMModel(alphas=[0.1, 0.5, 0.9])
    quantile_model.fit(
        train_df,
        feature_cols=FEATURE_COLS,
        categorical_cols=CATEGORICAL_FEATURES,
        val_frac=config['val_frac'],
        num_boost_round=150,  # Further reduced for memory stability
        early_stopping_rounds=20,
    )

    con.close()

    # Save model
    save_model(quantile_model, f"quantile_lightgbm_{window_label}")
    save_quantile_lightgbm_native(quantile_model, f"quantile_lightgbm_{window_label}")

    return quantile_model


def train_aggregated_models(window_label: str) -> Dict[str, object]:
    """Train direct aggregated models for L1, L2, L4 (Approach B)."""
    log.info("=" * 60)
    log.info(f"Training Aggregated Models - {window_label}")
    log.info("=" * 60)

    config = TRAIN_WINDOWS[window_label]
    models = {}

    from forecasting_data import AGG_FEATURE_COLS as _AFC
    # --- L1: Store x Department ---
    log.info("Loading L1 history...")
    l1_df = load_l1_history()
    l1_df = build_aggregated_features(l1_df, id_cols=['store_id', 'dept_id', 'cat_id'], price_col='mean_price')
    l1_feats = [c for c in _AFC if c in l1_df.columns]
    l1_train = prepare_aggregated_training_data(
        l1_df, id_cols=['store_id', 'dept_id', 'cat_id'],
        start_d=config['train_start'], end_d=config['train_end'],
        feature_cols=l1_feats,
    )
    log.info(f"L1 training data: {len(l1_train)} rows")

    l1_model = AggregatedLightGBMModel()
    l1_model.fit(
        l1_train,
        feature_cols=l1_feats,
        categorical_cols=[c for c in AGG_CATEGORICAL_FEATURES if c in l1_feats],
        val_frac=config['val_frac'],
        num_boost_round=200,
        early_stopping_rounds=30,
        level='L1',
    )
    models['L1'] = l1_model
    save_model(l1_model, f"aggregated_lightgbm_L1_{window_label}")
    save_aggregated_lightgbm_native(l1_model, f"aggregated_lightgbm_L1_{window_label}")

    del l1_df, l1_train
    gc.collect()

    # --- L2: Store x Category ---
    log.info("Loading L2 history...")
    l2_df = load_l2_history()
    l2_df = build_aggregated_features(l2_df, id_cols=['store_id', 'cat_id'], price_col='mean_price')
    l2_feats = [c for c in _AFC if c in l2_df.columns]
    l2_train = prepare_aggregated_training_data(
        l2_df, id_cols=['store_id', 'cat_id'],
        start_d=config['train_start'], end_d=config['train_end'],
        feature_cols=l2_feats,
    )
    log.info(f"L2 training data: {len(l2_train)} rows")

    l2_model = AggregatedLightGBMModel()
    l2_model.fit(
        l2_train,
        feature_cols=l2_feats,
        categorical_cols=[c for c in AGG_CATEGORICAL_FEATURES if c in l2_feats],
        val_frac=config['val_frac'],
        num_boost_round=200,
        early_stopping_rounds=30,
        level='L2',
    )
    models['L2'] = l2_model
    save_model(l2_model, f"aggregated_lightgbm_L2_{window_label}")
    save_aggregated_lightgbm_native(l2_model, f"aggregated_lightgbm_L2_{window_label}")

    del l2_df, l2_train
    gc.collect()

    # --- L4: National Department ---
    log.info("Loading National Department history...")
    nat_dept_df = load_national_dept_history()
    nat_dept_df = build_aggregated_features(nat_dept_df, id_cols=['dept_id', 'cat_id'], price_col=None)
    nat_dept_feats = [c for c in _AFC if c in nat_dept_df.columns]
    nat_dept_train = prepare_aggregated_training_data(
        nat_dept_df, id_cols=['dept_id', 'cat_id'],
        start_d=config['train_start'], end_d=config['train_end'],
        feature_cols=nat_dept_feats,
    )
    log.info(f"National Dept training data: {len(nat_dept_train)} rows")

    nat_dept_model = AggregatedLightGBMModel()
    nat_dept_model.fit(
        nat_dept_train,
        feature_cols=nat_dept_feats,
        categorical_cols=[c for c in AGG_CATEGORICAL_FEATURES if c in nat_dept_feats],
        val_frac=config['val_frac'],
        num_boost_round=200,
        early_stopping_rounds=30,
        level='L4_dept',
    )
    models['L4_dept'] = nat_dept_model
    save_model(nat_dept_model, f"aggregated_lightgbm_L4_dept_{window_label}")
    save_aggregated_lightgbm_native(nat_dept_model, f"aggregated_lightgbm_L4_dept_{window_label}")

    del nat_dept_df, nat_dept_train
    gc.collect()

    # --- L4: National Category ---
    log.info("Loading National Category history...")
    nat_cat_df = load_national_cat_history()
    nat_cat_df = build_aggregated_features(nat_cat_df, id_cols=['cat_id'], price_col=None)
    nat_cat_feats = [c for c in _AFC if c in nat_cat_df.columns]
    nat_cat_train = prepare_aggregated_training_data(
        nat_cat_df, id_cols=['cat_id'],
        start_d=config['train_start'], end_d=config['train_end'],
        feature_cols=nat_cat_feats,
    )
    log.info(f"National Cat training data: {len(nat_cat_train)} rows")

    nat_cat_model = AggregatedLightGBMModel()
    nat_cat_model.fit(
        nat_cat_train,
        feature_cols=nat_cat_feats,
        categorical_cols=[c for c in AGG_CATEGORICAL_FEATURES if c in nat_cat_feats],
        val_frac=config['val_frac'],
        num_boost_round=200,
        early_stopping_rounds=30,
        level='L4_cat',
    )
    models['L4_cat'] = nat_cat_model
    save_model(nat_cat_model, f"aggregated_lightgbm_L4_cat_{window_label}")
    save_aggregated_lightgbm_native(nat_cat_model, f"aggregated_lightgbm_L4_cat_{window_label}")

    del nat_cat_df, nat_cat_train
    gc.collect()

    # --- L4: Store-wide ---
    log.info("Loading Store-wide history...")
    store_wide_df = load_store_wide_history()
    store_wide_df = build_aggregated_features(store_wide_df, id_cols=['store_id'], price_col=None)
    store_wide_feats = [c for c in _AFC if c in store_wide_df.columns]
    store_wide_train = prepare_aggregated_training_data(
        store_wide_df, id_cols=['store_id'],
        start_d=config['train_start'], end_d=config['train_end'],
        feature_cols=store_wide_feats,
    )
    log.info(f"Store-wide training data: {len(store_wide_train)} rows")

    store_wide_model = AggregatedLightGBMModel()
    store_wide_model.fit(
        store_wide_train,
        feature_cols=store_wide_feats,
        categorical_cols=[c for c in AGG_CATEGORICAL_FEATURES if c in store_wide_feats],
        val_frac=config['val_frac'],
        num_boost_round=200,
        early_stopping_rounds=30,
        level='L4_store',
    )
    models['L4_store'] = store_wide_model
    save_model(store_wide_model, f"aggregated_lightgbm_L4_store_{window_label}")
    save_aggregated_lightgbm_native(store_wide_model, f"aggregated_lightgbm_L4_store_{window_label}")

    del store_wide_df, store_wide_train
    gc.collect()

    return models


def train_baselines(train_df: pd.DataFrame) -> Dict[str, object]:
    """Train all baseline models."""
    baselines = {
        'naive': NaiveModel(),
        'seasonal_naive_7': SeasonalNaiveModel(season_length=7),
        'seasonal_naive_28': SeasonalNaiveModel(season_length=28),
        'moving_average_7': MovingAverageModel(window=7),
        'moving_average_28': MovingAverageModel(window=28),
        'ets': ETSModel(alpha=0.3),
        'croston': CrostonModel(alpha_demand=0.1, alpha_interval=0.1),
    }

    for name, model in baselines.items():
        log.info(f"Training baseline: {name}")
        model.fit(train_df, FEATURE_COLS)

    return baselines


def evaluate_on_window(
    model,
    test_df: pd.DataFrame,
    model_name: str,
    window_label: str,
    horizon: int = 28,
    y_pred_override: np.ndarray = None
) -> Dict:
    """Evaluate a model on a test window."""
    if test_df.empty and y_pred_override is None:
        log.warning(f"No test data for {window_label} {horizon}d")
        return {}

    if model is None:
        log.warning(f"Model '{model_name}' is None, skipping evaluation")
        return {}

    if y_pred_override is not None:
        y_true = test_df[TARGET_COL].values if not test_df.empty else np.array([])
        y_pred = y_pred_override
    else:
        y_true = test_df[TARGET_COL].values
        y_pred = model.predict(test_df)

    # Ensure same length
    min_len = min(len(y_true), len(y_pred))
    y_true = y_true[:min_len]
    y_pred = y_pred[:min_len]

    metrics = evaluate_predictions(y_true, y_pred)
    metrics['model'] = model_name
    metrics['window'] = window_label
    metrics['horizon'] = horizon
    metrics['n_samples'] = min_len

    log.info(f"  {model_name} | {window_label} | H{horizon}: MAE={metrics['MAE']:.4f}, RMSE={metrics['RMSE']:.4f}, WAPE={metrics['WAPE']:.4f}")

    return metrics


def evaluate_quantile_on_window(
    quantile_model,
    test_df: pd.DataFrame,
    window_label: str,
    horizon: int = 28,
    quantile_preds: dict = None
) -> Dict:
    """Evaluate quantile model (pinball loss, coverage)."""
    if len(test_df) == 0 and quantile_preds is None:
        return {}

    if quantile_preds is not None:
        preds = quantile_preds
        y_true = test_df[TARGET_COL].values if len(test_df) > 0 else np.array([])
    else:
        y_true = test_df[TARGET_COL].values
        preds = quantile_model.predict(test_df)

    results = {}
    for alpha in quantile_model.alphas:
        y_pred = preds[alpha][:len(y_true)]

        # Pinball loss
        pinball = np.mean(np.where(y_true >= y_pred,
                                   alpha * (y_true - y_pred),
                                   (1 - alpha) * (y_pred - y_true)))

        # Coverage for P10/P90 interval
        if alpha == 0.1:
            p10 = y_pred
        elif alpha == 0.9:
            p90 = y_pred

    # Interval coverage
    if 'p10' in locals() and 'p90' in locals():
        coverage = np.mean((y_true >= p10) & (y_true <= p90))
    else:
        coverage = np.nan

    results = {
        'model': 'quantile_lightgbm',
        'window': window_label,
        'horizon': horizon,
        'pinball_10': pinball if 'pinball' in locals() else np.nan,
        'pinball_50': np.mean(np.abs(y_true - preds[0.5][:len(y_true)])),
        'pinball_90': pinball if 'pinball' in locals() else np.nan,
        'coverage_80': coverage,
        'n_samples': len(y_true),
    }

    log.info(f"  quantile_lightgbm | {window_label} | H{horizon}: Pinball50={results['pinball_50']:.4f}, Coverage={coverage:.3f}")

    return results


def run_backtesting(
    global_model: GlobalLightGBMTrainer,
    quantile_model: QuantileLightGBMModel,
    aggregated_models: Dict[str, object],
    baselines: Dict[str, object],
    window_label: str,
    multi_horizon: bool = True
) -> List[Dict]:
    """Run backtesting evaluation on a specific window."""
    log.info("=" * 60)
    log.info(f"Backtesting - {window_label}")
    log.info("=" * 60)

    config = TRAIN_WINDOWS[window_label]
    con = get_con()

    all_results = []

    # Get the test windows for this training window
    if multi_horizon:
        all_windows = prepare_multi_horizon_backtest_windows()
        test_windows = [w for w in all_windows if w['train_start'] == config['train_start'] and w['train_end'] == config['train_end']]
    else:
        test_windows = [w for w in prepare_backtest_windows() if w['label'] == window_label]

    for window in test_windows:
        horizon = window['horizon']
        horizon_name = window.get('horizon_name', f"H{horizon//7}")

        log.info(f"Evaluating {window['label']} (horizon={horizon} days)")

        # Batched L3 backtesting to stay within DuckDB 4 GB memory limit
        BATCH_SIZE = 5000
        all_ids_sql = f"""
            SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {window['test_start']} AND {window['test_end']}
        """
        all_ids = [r[0] for r in con.execute(all_ids_sql).fetchall()]
        log.info(f"  Backtesting {len(all_ids)} item-stores in batches of {BATCH_SIZE}")

        # Accumulators for aggregate metrics across batches
        global_y_true = []
        global_y_pred = []
        quantile_preds = {0.1: [], 0.5: [], 0.9: []}
        baseline_preds = {name: [] for name in baselines.keys()}

        n_batches = (len(all_ids) + BATCH_SIZE - 1) // BATCH_SIZE
        for bi in range(n_batches):
            batch_ids = all_ids[bi * BATCH_SIZE : (bi + 1) * BATCH_SIZE]
            batch_test = load_backtest_data(con, window, id_batch=batch_ids)[1]
            if batch_test.empty:
                continue

            # Baselines
            for name, model in baselines.items():
                baseline_preds[name].extend(model.predict(batch_test).tolist())

            # Global LightGBM
            global_y_true.extend(batch_test[TARGET_COL].values.tolist())
            global_y_pred.extend(global_model.predict(batch_test).tolist())

            # Quantile
            qpreds = quantile_model.predict(batch_test)
            for alpha in quantile_preds:
                quantile_preds[alpha].extend(qpreds[alpha].tolist())

            log.info(f"  Batch {bi+1}/{n_batches} done ({len(batch_ids)} ids)")

        # Build consolidated test_df from accumulated data for metric computation
        # Reconstruct a minimal DataFrame for evaluate_on_window compatibility
        import numpy as np
        test_df = pd.DataFrame({
            TARGET_COL: global_y_true,
        })
        # Store predictions as attributes for metric computation
        test_df.attrs['global_pred'] = np.array(global_y_pred)
        test_df.attrs['baseline_preds'] = {k: np.array(v) for k, v in baseline_preds.items()}
        test_df.attrs['quantile_preds'] = {k: np.array(v) for k, v in quantile_preds.items()}

        if not global_y_true:
            log.warning(f"No test data for {window['label']}")
            continue

        # --- Evaluate baselines ---
        for name, model in baselines.items():
            metrics = evaluate_on_window(
                model, test_df, name, window['label'], horizon,
                y_pred_override=baseline_preds[name]
            )
            metrics['approach'] = 'baseline'
            all_results.append(metrics)

        # --- Evaluate Global LightGBM (Approach A) ---
        metrics = evaluate_on_window(
            global_model, test_df, 'global_lightgbm', window['label'], horizon,
            y_pred_override=global_y_pred
        )
        metrics['approach'] = 'A_bottom_up'
        all_results.append(metrics)

        # --- Evaluate Quantile LightGBM (Approach A) ---
        q_metrics = evaluate_quantile_on_window(
            quantile_model, test_df, window['label'], horizon,
            quantile_preds=quantile_preds
        )
        q_metrics['approach'] = 'A_bottom_up'
        all_results.append(q_metrics)

        # --- Evaluate Aggregated Models (Approach B) ---
        # L1: Store x Department
        l1_test = load_aggregated_backtest_data(
            load_l1_history(), window, ['store_id', 'dept_id', 'cat_id']
        )[1]
        l1_test_feat = build_aggregated_features(l1_test, ['store_id', 'dept_id', 'cat_id'], 'mean_price')
        l1_test_prep = prepare_aggregated_training_data(l1_test_feat, ['store_id', 'dept_id', 'cat_id'],
                                                         window['test_start'], window['test_end'])

        if not l1_test_prep.empty and aggregated_models.get('L1') is not None:
            metrics = evaluate_on_window(aggregated_models['L1'], l1_test_prep,
                                         'aggregated_lightgbm_L1', window['label'], horizon)
            metrics['approach'] = 'B_direct'
            metrics['level'] = 'L1'
            all_results.append(metrics)

        # L2: Store x Category
        l2_test = load_aggregated_backtest_data(
            load_l2_history(), window, ['store_id', 'cat_id']
        )[1]
        l2_test_feat = build_aggregated_features(l2_test, ['store_id', 'cat_id'], 'mean_price')
        l2_test_prep = prepare_aggregated_training_data(l2_test_feat, ['store_id', 'cat_id'],
                                                         window['test_start'], window['test_end'])

        if not l2_test_prep.empty and aggregated_models.get('L2') is not None:
            metrics = evaluate_on_window(aggregated_models['L2'], l2_test_prep,
                                         'aggregated_lightgbm_L2', window['label'], horizon)
            metrics['approach'] = 'B_direct'
            metrics['level'] = 'L2'
            all_results.append(metrics)

        # L4: National Department
        nat_dept_test = load_aggregated_backtest_data(
            load_national_dept_history(), window, ['dept_id', 'cat_id']
        )[1]
        nat_dept_test_feat = build_aggregated_features(nat_dept_test, ['dept_id', 'cat_id'], None)
        nat_dept_test_prep = prepare_aggregated_training_data(nat_dept_test_feat, ['dept_id', 'cat_id'],
                                                               window['test_start'], window['test_end'])

        if not nat_dept_test_prep.empty and aggregated_models.get('L4_dept') is not None:
            metrics = evaluate_on_window(aggregated_models['L4_dept'], nat_dept_test_prep,
                                         'aggregated_lightgbm_L4_dept', window['label'], horizon)
            metrics['approach'] = 'B_direct'
            metrics['level'] = 'L4_dept'
            all_results.append(metrics)

        # L4: National Category
        nat_cat_test = load_aggregated_backtest_data(
            load_national_cat_history(), window, ['cat_id']
        )[1]
        nat_cat_test_feat = build_aggregated_features(nat_cat_test, ['cat_id'], None)
        nat_cat_test_prep = prepare_aggregated_training_data(nat_cat_test_feat, ['cat_id'],
                                                              window['test_start'], window['test_end'])

        if not nat_cat_test_prep.empty and aggregated_models.get('L4_cat') is not None:
            metrics = evaluate_on_window(aggregated_models['L4_cat'], nat_cat_test_prep,
                                         'aggregated_lightgbm_L4_cat', window['label'], horizon)
            metrics['approach'] = 'B_direct'
            metrics['level'] = 'L4_cat'
            all_results.append(metrics)

        # L4: Store-wide
        store_wide_test = load_aggregated_backtest_data(
            load_store_wide_history(), window, ['store_id']
        )[1]
        store_wide_test_feat = build_aggregated_features(store_wide_test, ['store_id'], None)
        store_wide_test_prep = prepare_aggregated_training_data(store_wide_test_feat, ['store_id'],
                                                                 window['test_start'], window['test_end'])

        if not store_wide_test_prep.empty and aggregated_models.get('L4_store') is not None:
            metrics = evaluate_on_window(aggregated_models['L4_store'], store_wide_test_prep,
                                         'aggregated_lightgbm_L4_store', window['label'], horizon)
            metrics['approach'] = 'B_direct'
            metrics['level'] = 'L4_store'
            all_results.append(metrics)

    con.close()
    return all_results


def main(resume: bool = False, skip_window1_training: bool = False):
    """Main Phase 2 training and evaluation pipeline."""
    log.info("Starting Phase 2: Global & Aggregated Forecasting Models")

    if resume:
        log.info("Resume mode enabled.")
    else:
        # Fresh run: clear any stale checkpoint
        try:
            clear_checkpoint()
            log.info("Cleared any stale checkpoint (fresh run).")
        except Exception as e:
            log.warning("Could not clear checkpoint: %s", e)

    all_results = []

    for window_label in ['window_1', 'window_2']:
        if skip_window1_training and window_label == 'window_1':
            log.info("Skipping Window 1 TRAINING (loading existing artifacts for backtesting)...")
            global_model = load_model('global_lightgbm_window_1')
            quantile_model = load_model('quantile_lightgbm_window_1')
            aggregated_models = {
                'L1': load_model('aggregated_lightgbm_L1_window_1'),
                'L2': load_model('aggregated_lightgbm_L2_window_1'),
            }
            for lvl, key in [('L4_dept', 'aggregated_lightgbm_L4_dept_window_1'),
                             ('L4_cat', 'aggregated_lightgbm_L4_cat_window_1'),
                             ('L4_store', 'aggregated_lightgbm_L4_store_window_1')]:
                try:
                    aggregated_models[lvl] = load_model(key)
                except FileNotFoundError:
                    aggregated_models[lvl] = None
            baselines = {}
            config = TRAIN_WINDOWS[window_label]
            con = get_con()
            all_ids_sql = f"""
                SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
                WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
            """
            all_ids = [row[0] for row in con.execute(all_ids_sql).fetchall()]
            if len(all_ids) > SAMPLE_SIZES[window_label]:
                id_info_sql = f"""
                    SELECT DISTINCT id, store_id, cat_id
                    FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
                    WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
                    AND id IN ({','.join(f"'{i}'" for i in all_ids)})
                """
                id_df = con.execute(id_info_sql).fetchdf()
                n_groups = id_df['store_id'].nunique() * id_df['cat_id'].nunique()
                per_group = max(1, SAMPLE_SIZES[window_label] // n_groups)
                sampled = id_df.groupby(['store_id', 'cat_id'], group_keys=False).apply(
                    lambda g: g.sample(n=min(len(g), per_group), random_state=42)
                )
                sampled_ids = sampled['id'].tolist()[:SAMPLE_SIZES[window_label]]
            else:
                sampled_ids = all_ids
            train_df = load_backtest_data(
                con,
                {'train_start': config['train_start'], 'train_end': config['train_end'],
                 'test_start': config['train_end']+1, 'test_end': config['train_end']+28},
                id_batch=sampled_ids
            )[0]
            con.close()
            log.info(f"Loaded {len(train_df)} training rows for baselines")
            baselines = train_baselines(train_df)

            results = run_backtesting(
                global_model, quantile_model, aggregated_models, baselines,
                window_label, multi_horizon=True
            )
            all_results.extend(results)

            del train_df, baselines, global_model, quantile_model, aggregated_models
            gc.collect()
            continue
        log.info(f"\n{'='*80}")
        log.info(f"PROCESSING {window_label.upper()}")
        log.info(f"{'='*80}")

        config = TRAIN_WINDOWS[window_label]
        sample_n = SAMPLE_SIZES[window_label]

        con = get_con()

        # Load training data for baselines (sampled)
        all_ids_sql = f"""
            SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
        """
        all_ids = [row[0] for row in con.execute(all_ids_sql).fetchall()]

        if len(all_ids) > sample_n:
            id_info_sql = f"""
                SELECT DISTINCT id, store_id, cat_id
                FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
                WHERE d_num BETWEEN {config['train_start']} AND {config['train_end']}
                AND id IN ({','.join(f"'{i}'" for i in all_ids)})
            """
            id_df = con.execute(id_info_sql).fetchdf()
            n_groups = id_df['store_id'].nunique() * id_df['cat_id'].nunique()
            per_group = max(1, sample_n // n_groups)

            sampled = id_df.groupby(['store_id', 'cat_id'], group_keys=False).apply(
                lambda g: g.sample(n=min(len(g), per_group), random_state=42)
            )
            sampled_ids = sampled['id'].tolist()[:sample_n]
        else:
            sampled_ids = all_ids

        log.info(f"Loading training data for {len(sampled_ids)} sampled IDs...")
        train_df = load_backtest_data(
            con,
            {'train_start': config['train_start'], 'train_end': config['train_end'],
             'test_start': config['train_end']+1, 'test_end': config['train_end']+28},
            id_batch=sampled_ids
        )[0]

        log.info(f"Loaded {len(train_df)} training rows")
        con.close()

        # Train baselines
        log.info("Training baseline models...")
        baselines = train_baselines(train_df)

        # Train Global LightGBM
        global_model = train_global_lightgbm(window_label, sample_n, resume=resume)

        # Train Quantile LightGBM
        quantile_model = train_quantile_lightgbm(window_label, sample_n)

        # Train Aggregated Models
        aggregated_models = train_aggregated_models(window_label)

        # Run backtesting
        results = run_backtesting(
            global_model, quantile_model, aggregated_models, baselines,
            window_label, multi_horizon=True
        )
        all_results.extend(results)

        # Free memory
        del train_df, baselines, global_model, quantile_model, aggregated_models
        gc.collect()

    # Save all results
    results_df = pd.DataFrame(all_results)
    results_path = FORECAST_DIR / "phase2_backtest_results.parquet"
    results_df.to_parquet(results_path, index=False)
    log.info(f"Saved backtest results to {results_path}")

    # Print summary
    log.info("\n" + "=" * 80)
    log.info("PHASE 2 BACKTEST SUMMARY")
    log.info("=" * 80)

    for approach in ['baseline', 'A_bottom_up', 'B_direct']:
        subset = results_df[results_df['approach'] == approach]
        if len(subset) > 0:
            log.info(f"\n{approach.upper()} Models:")
            summary = subset.groupby(['model', 'horizon']).agg({
                'MAE': 'mean', 'RMSE': 'mean', 'WAPE': 'mean', 'n_samples': 'sum'
            }).round(4)
            log.info(f"\n{summary}")

    log.info("\nPhase 2 complete!")

    return results_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint if available")
    parser.add_argument("--skip-window1-training", action="store_true", help="Skip Window 1 training, load existing artifacts")
    args = parser.parse_args()
    main(resume=args.resume, skip_window1_training=args.skip_window1_training)