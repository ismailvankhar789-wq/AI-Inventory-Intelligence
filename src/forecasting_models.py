"""
Stage 4: Forecasting Models
AI-Powered Inventory & Demand Intelligence System

Implements baseline models (Naive, Seasonal Naive, Moving Average, ETS, Croston),
LightGBM point forecasts, and Quantile LightGBM for prediction intervals (P10/P50/P90).

All models use the same 1-day-ahead setup: features at time t predict sales[t].
LightGBM handles categorical features natively via the categorical_feature parameter.
Quantile models use pinball loss for calibrated prediction intervals.
"""

import gc
import logging
import os
import pickle
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import mean_absolute_error, mean_squared_error

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
FORECAST_DIR = ROOT / "data" / "processed" / "forecasting"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
FORECAST_DIR.mkdir(parents=True, exist_ok=True)

log = logging.getLogger("forecasting_models")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# ----------------------------------------------------------------------------
# Metric helpers
# ----------------------------------------------------------------------------
def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Weighted Absolute Percentage Error = sum(|y_true - y_pred|) / sum(|y_true|)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    denom = np.sum(np.abs(y_true))
    if denom == 0:
        return 0.0 if np.sum(np.abs(y_true - y_pred)) == 0 else float('inf')
    return float(np.sum(np.abs(y_true - y_pred)) / denom)


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute MAE, RMSE, WAPE for a set of predictions."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    w = wape(y_true, y_pred)
    return {'MAE': mae, 'RMSE': rmse, 'WAPE': w}


# ----------------------------------------------------------------------------
# Baselines
# ----------------------------------------------------------------------------
class NaiveModel:
    """
    Naive forecast: sales[t] = sales[t-1] (uses the sales_lag_1 feature).

    predict() accepts a feature DataFrame and returns per-row predictions,
    so output length matches the number of test rows.
    """

    def __init__(self):
        self.last_sales: Dict[str, float] = {}

    def fit(self, df: pd.DataFrame, feature_cols: List[str]):
        """Record the last sales value for each id (fallback for missing lags)."""
        if df.empty:
            self.last_sales = {}
            return self
        last = df.sort_values('d_num').groupby('id')['sales'].last()
        self.last_sales = last.to_dict()
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict sales[t] = sales_lag_1 for each row; fallback to last sales per id."""
        if 'sales_lag_1' in X.columns:
            preds = X['sales_lag_1'].to_numpy(dtype=float)
            # Fill NaN lags (e.g. first day) with last observed sales per id
            nan_mask = np.isnan(preds)
            if nan_mask.any() and 'id' in X.columns and self.last_sales:
                for i in np.where(nan_mask)[0]:
                    id_ = X.iloc[i]['id']
                    preds[i] = self.last_sales.get(id_, 0.0)
            return np.nan_to_num(preds, nan=0.0)
        # Fallback: no features available, use last sales per id
        ids = X['id'].tolist() if 'id' in X.columns else []
        return np.array([self.last_sales.get(id_, 0.0) for id_ in ids], dtype=float)


class SeasonalNaiveModel:
    """
    Seasonal Naive forecast: sales[t] = sales[t - season_length].
    Default season_length=7 (weekly seasonality).
    Uses the sales_lag_{season_length} feature for per-row predictions.
    Falls back to last observed sales if the lagged value is unavailable.
    """

    def __init__(self, season_length: int = 7):
        self.season_length = season_length
        self.last_sales: Dict[str, float] = {}
        self.lag_col: str = f'sales_lag_{season_length}'

    def fit(self, df: pd.DataFrame, feature_cols: List[str]):
        if df.empty:
            self.last_sales = {}
            return self
        df_sorted = df.sort_values(['id', 'd_num'])
        self.last_sales = df_sorted.groupby('id')['sales'].last().to_dict()
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict sales[t] = sales_lag_{season_length} per row; fallback to last sales."""
        if self.lag_col in X.columns:
            preds = X[self.lag_col].to_numpy(dtype=float)
            nan_mask = np.isnan(preds)
            if nan_mask.any() and 'id' in X.columns and self.last_sales:
                for i in np.where(nan_mask)[0]:
                    id_ = X.iloc[i]['id']
                    preds[i] = self.last_sales.get(id_, 0.0)
            return np.nan_to_num(preds, nan=0.0)
        ids = X['id'].tolist() if 'id' in X.columns else []
        return np.array([self.last_sales.get(id_, 0.0) for id_ in ids], dtype=float)


class MovingAverageModel:
    """
    Moving Average forecast: sales[t] = mean of last `window` observed sales.
    Uses the rolling_mean_{window} feature for per-row predictions.
    Falls back to last observed sales, then 0.
    """

    def __init__(self, window: int = 7):
        self.window = window
        self.last_sales: Dict[str, float] = {}
        self.roll_col: str = f'rolling_mean_{window}'

    def fit(self, df: pd.DataFrame, feature_cols: List[str]):
        if df.empty:
            self.last_sales = {}
            return self
        df_sorted = df.sort_values(['id', 'd_num'])
        self.last_sales = df_sorted.groupby('id')['sales'].last().to_dict()
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict sales[t] = rolling_mean_{window} per row; fallback to last sales."""
        if self.roll_col in X.columns:
            preds = X[self.roll_col].to_numpy(dtype=float)
            nan_mask = np.isnan(preds)
            if nan_mask.any() and 'id' in X.columns and self.last_sales:
                for i in np.where(nan_mask)[0]:
                    id_ = X.iloc[i]['id']
                    preds[i] = self.last_sales.get(id_, 0.0)
            return np.nan_to_num(preds, nan=0.0)
        ids = X['id'].tolist() if 'id' in X.columns else []
        return np.array([self.last_sales.get(id_, 0.0) for id_ in ids], dtype=float)


class ETSModel:
    """
    Exponential Smoothing (ETS) baseline for demand forecasting.
    Uses simple exponential smoothing with configurable alpha.
    Falls back to last observed sales for initial level.
    """

    def __init__(self, alpha: float = 0.3):
        self.alpha = alpha
        self.level: Dict[str, float] = {}

    def fit(self, df: pd.DataFrame, feature_cols: List[str]):
        if df.empty:
            self.level = {}
            return self
        df_sorted = df.sort_values(['id', 'd_num'])
        for id_, group in df_sorted.groupby('id'):
            sales = group['sales'].values
            level = sales[0]
            for s in sales[1:]:
                level = self.alpha * s + (1 - self.alpha) * level
            self.level[id_] = level
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict using the last estimated level per id."""
        ids = X['id'].tolist() if 'id' in X.columns else []
        return np.array([self.level.get(id_, 0.0) for id_ in ids], dtype=float)


class CrostonModel:
    """
    Croston's method for intermittent demand forecasting.
    Separately forecasts demand size and inter-demand interval.
    Uses simple exponential smoothing for both components.
    """

    def __init__(self, alpha_demand: float = 0.1, alpha_interval: float = 0.1):
        self.alpha_demand = alpha_demand
        self.alpha_interval = alpha_interval
        self.demand_level: Dict[str, float] = {}
        self.interval_level: Dict[str, float] = {}

    def fit(self, df: pd.DataFrame, feature_cols: List[str]):
        if df.empty:
            self.demand_level = {}
            self.interval_level = {}
            return self
        df_sorted = df.sort_values(['id', 'd_num'])
        for id_, group in df_sorted.groupby('id'):
            sales = group['sales'].values
            # Extract non-zero demands and intervals
            nonzero_indices = np.where(sales > 0)[0]
            if len(nonzero_indices) == 0:
                # All zeros: demand level = 0, interval = large
                self.demand_level[id_] = 0.0
                self.interval_level[id_] = len(sales) + 1
                continue

            demands = sales[nonzero_indices]
            intervals = np.diff(nonzero_indices, prepend=-1)  # intervals between non-zero

            # Smooth demand sizes
            demand_level = demands[0]
            for d in demands[1:]:
                demand_level = self.alpha_demand * d + (1 - self.alpha_demand) * demand_level

            # Smooth intervals
            interval_level = intervals[0] if len(intervals) > 0 else len(sales)
            for i in intervals[1:]:
                interval_level = self.alpha_interval * i + (1 - self.alpha_interval) * interval_level

            self.demand_level[id_] = demand_level
            self.interval_level[id_] = max(interval_level, 1.0)  # avoid division by zero

        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict = demand_level / interval_level (average demand per period)."""
        ids = X['id'].tolist() if 'id' in X.columns else []
        preds = []
        for id_ in ids:
            demand = self.demand_level.get(id_, 0.0)
            interval = self.interval_level.get(id_, 1.0)
            preds.append(demand / interval if interval > 0 else 0.0)
        return np.array(preds, dtype=float)


# ----------------------------------------------------------------------------
# LightGBM models (Point & Quantile)
# ----------------------------------------------------------------------------
class LightGBMModel:
    """
    LightGBM regressor for demand forecasting (point forecast).

    Uses categorical_feature parameter for native categorical handling.
    Early stopping with a validation split from the training data.
    """

    def __init__(self, params: Optional[Dict] = None, random_state: int = 42):
        default_params = {
            'objective': 'regression',
            'metric': 'mae',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.8,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'min_child_samples': 20,
            'verbose': -1,
            'nthread': 4,
            'seed': random_state,
        }
        self.params = default_params if params is None else {**default_params, **params}
        self.model: Optional[lgb.Booster] = None
        self.feature_cols: List[str] = []
        self.categorical_cols: List[str] = []
        self.best_iteration: Optional[int] = None

    def fit(self, df: pd.DataFrame, feature_cols: List[str], categorical_cols: List[str],
            val_frac: float = 0.1, num_boost_round: int = 1000,
            early_stopping_rounds: int = 50):
        """
        Train LightGBM with a chronological validation split (last val_frac of dates).

        Parameters
        ----------
        df : pd.DataFrame
            Training data with features + target 'sales'.
        feature_cols : list of str
            Feature column names.
        categorical_cols : list of str
            Categorical feature column names (must be category dtype in df).
        val_frac : float
            Fraction of most recent dates to hold out for early stopping.
        num_boost_round : int
            Max boosting rounds.
        early_stopping_rounds : int
            Early stopping patience.
        """
        self.feature_cols = list(feature_cols)
        self.categorical_cols = [c for c in categorical_cols if c in feature_cols]

        if df.empty:
            log.warning("LightGBM fit: empty training DataFrame.")
            return self

        # Sort by date for chronological validation split
        df = df.sort_values('d_num')
        n_val = max(1, int(len(df) * val_frac))
        split_idx = len(df) - n_val
        train_df = df.iloc[:split_idx].copy()
        val_df = df.iloc[split_idx:].copy()

        X_train = train_df[self.feature_cols]
        y_train = train_df['sales'].values
        X_val = val_df[self.feature_cols]
        y_val = val_df['sales'].values

        # Ensure categorical columns are category dtype
        for c in self.categorical_cols:
            if c in X_train.columns:
                X_train[c] = X_train[c].astype('category')
            if c in X_val.columns:
                X_val[c] = X_val[c].astype('category')

        train_data = lgb.Dataset(X_train, label=y_train, categorical_feature=self.categorical_cols)
        val_data = lgb.Dataset(X_val, label=y_val, reference=train_data,
                               categorical_feature=self.categorical_cols)

        log.info("LightGBM training: %d train rows, %d val rows, %d features, %d categorical",
                 len(train_df), len(val_df), len(self.feature_cols), len(self.categorical_cols))

        self.model = lgb.train(
            self.params,
            train_data,
            num_boost_round=num_boost_round,
            valid_sets=[val_data],
            callbacks=[
                lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                lgb.log_evaluation(period=200),
            ],
        )
        self.best_iteration = self.model.best_iteration
        log.info("LightGBM training complete. Best iteration: %s", self.best_iteration)
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Predict on a DataFrame. Returns zeros if model not fitted."""
        if self.model is None:
            return np.zeros(len(df), dtype=float)
        X = df[self.feature_cols].copy()
        for c in self.categorical_cols:
            if c in X.columns:
                X[c] = X[c].astype('category')
        return self.model.predict(X, num_iteration=self.best_iteration)


class QuantileLightGBMModel:
    """
    LightGBM quantile regressor for prediction intervals (P10, P50, P90).

    Uses pinball loss (quantile regression) for calibrated intervals.
    Trains three separate models for alpha=0.1, 0.5, 0.9.
    """

    def __init__(self, alphas: List[float] = None, params: Optional[Dict] = None,
                 random_state: int = 42):
        self.alphas = alphas if alphas is not None else [0.1, 0.5, 0.9]
        self.models: Dict[float, lgb.Booster] = {}
        self.feature_cols: List[str] = []
        self.categorical_cols: List[str] = []
        self.best_iterations: Dict[float, int] = {}

        default_params = {
            'objective': 'quantile',
            'metric': 'quantile',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.8,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'min_child_samples': 20,
            'verbose': -1,
            'nthread': 4,
            'seed': random_state,
        }
        self.base_params = default_params if params is None else {**default_params, **params}

    def fit(self, df: pd.DataFrame, feature_cols: List[str], categorical_cols: List[str],
            val_frac: float = 0.1, num_boost_round: int = 1000,
            early_stopping_rounds: int = 50):
        """
        Train three quantile LightGBM models with chronological validation split.
        """
        self.feature_cols = list(feature_cols)
        self.categorical_cols = [c for c in categorical_cols if c in feature_cols]

        if df.empty:
            log.warning("QuantileLightGBM fit: empty training DataFrame.")
            return self

        # Sort by date for chronological validation split
        df = df.sort_values('d_num')
        n_val = max(1, int(len(df) * val_frac))
        split_idx = len(df) - n_val
        train_df = df.iloc[:split_idx].copy()
        val_df = df.iloc[split_idx:].copy()

        X_train = train_df[self.feature_cols]
        X_val = val_df[self.feature_cols]

        # Ensure categorical columns are category dtype
        for c in self.categorical_cols:
            if c in X_train.columns:
                X_train[c] = X_train[c].astype('category')
            if c in X_val.columns:
                X_val[c] = X_val[c].astype('category')

        for alpha in self.alphas:
            log.info("Training quantile model: alpha=%.1f", alpha)

            params = {**self.base_params, 'alpha': alpha}

            y_train = train_df['sales'].values
            y_val = val_df['sales'].values

            train_data = lgb.Dataset(X_train, label=y_train, categorical_feature=self.categorical_cols)
            val_data = lgb.Dataset(X_val, label=y_val, reference=train_data,
                                   categorical_feature=self.categorical_cols)

            model = lgb.train(
                params,
                train_data,
                num_boost_round=num_boost_round,
                valid_sets=[val_data],
                callbacks=[
                    lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                    lgb.log_evaluation(period=200),
                ],
            )

            self.models[alpha] = model
            self.best_iterations[alpha] = model.best_iteration
            log.info("  Quantile alpha=%.1f: best iteration=%d", alpha, model.best_iteration)

        return self

    def predict(self, df: pd.DataFrame) -> Dict[float, np.ndarray]:
        """Predict quantiles on a DataFrame. Returns dict of alpha -> predictions."""
        if not self.models:
            return {alpha: np.zeros(len(df), dtype=float) for alpha in self.alphas}

        X = df[self.feature_cols].copy()
        for c in self.categorical_cols:
            if c in X.columns:
                X[c] = X[c].astype('category')

        predictions = {}
        for alpha in self.alphas:
            model = self.models[alpha]
            pred = model.predict(X, num_iteration=self.best_iterations[alpha])
            predictions[alpha] = np.maximum(pred, 0.0)  # Sales cannot be negative

        return predictions

    def predict_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict and return a DataFrame with quantile columns."""
        preds = self.predict(df)
        result = df[['id', 'd_num']].copy() if {'id', 'd_num'}.issubset(df.columns) else pd.DataFrame(index=df.index)
        for alpha in self.alphas:
            col_name = f'q_{int(alpha*100):02d}'
            result[col_name] = preds[alpha]
        return result


# ----------------------------------------------------------------------------
# Global LightGBM Trainer (Batched Training for Memory Efficiency)
# ----------------------------------------------------------------------------
class GlobalLightGBMTrainer:
    """
    Batched global LightGBM trainer for memory-efficient training on all 30,490 item-stores.

    Uses DuckDB to stream feature rows in chronological date blocks (chunks),
    with stratified sampling per chunk if needed, ensuring every eligible
    item-store contributes training observations.

    Uses LightGBM's `init_model` parameter for incremental training across chunks
    to avoid memory issues from concatenating all training data.
    """

    def __init__(self, feature_cols: List[str], categorical_cols: List[str],
                 params: Optional[Dict] = None, random_state: int = 42,
                 chunk_days: int = 60, max_rows_per_chunk: int = 2_000_000):
        """
        Parameters
        ----------
        feature_cols : list of str
            Feature column names.
        categorical_cols : list of str
            Categorical feature column names.
        params : dict, optional
            LightGBM parameters.
        random_state : int
            Random seed.
        chunk_days : int
            Number of days per chronological chunk (e.g., 60 days = ~31 chunks for 1913 days).
        max_rows_per_chunk : int
            Max rows per chunk before stratified sampling.
        """
        self.feature_cols = feature_cols
        self.categorical_cols = categorical_cols
        self.chunk_days = chunk_days
        self.max_rows_per_chunk = max_rows_per_chunk
        self.random_state = random_state

        default_params = {
            'objective': 'regression',
            'metric': 'mae',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.8,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'min_child_samples': 20,
            'verbose': -1,
            'nthread': 4,
            'seed': random_state,
        }
        self.params = default_params if params is None else {**default_params, **params}

        self.model: Optional[lgb.Booster] = None
        self.best_iteration: Optional[int] = None
        self.training_coverage: Dict = {}

    def fit(self, con, train_start_d: int, train_end_d: int,
            num_boost_round: int = 1000, early_stopping_rounds: int = 50,
            val_frac: float = 0.1,
            resume_chunk_count: int = 0,
            init_model_path: Optional[Path] = None,
            checkpoint_callback=None) -> 'GlobalLightGBMTrainer':
        """
        Train global LightGBM using batched chronological chunks via DuckDB
        with incremental training (init_model) to stay within memory limits.

        Parameters
        ----------
        con : duckdb connection
            DuckDB connection to the source Parquet.
        train_start_d : int
            Start day number for training (e.g., 1).
        train_end_d : int
            End day number for training (e.g., 1857 for Window 1).
        num_boost_round : int
            Max boosting rounds per chunk (total rounds = num_boost_round * n_chunks approximately).
        early_stopping_rounds : int
            Early stopping patience.
        val_frac : float
            Fraction of most recent dates to use for validation.

        Returns
        -------
        self
        """
        import duckdb

        log.info("GlobalLightGBMTrainer: Training on d_%d to d_%d", train_start_d, train_end_d)
        log.info("  Chunk size: %d days, max rows/chunk: %d", self.chunk_days, self.max_rows_per_chunk)

        # Step 1: Get all unique IDs that have data in the training window
        all_ids_sql = f"""
            SELECT DISTINCT id FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {train_start_d} AND {train_end_d}
        """
        all_ids = [row[0] for row in con.execute(all_ids_sql).fetchall()]
        log.info("  Total unique item-stores in training window: %d", len(all_ids))
        self.training_coverage['total_ids_in_window'] = len(all_ids)

        # Step 2: Prepare validation data range (we'll reload for each chunk to avoid LightGBM reference issues)
        val_start_d = train_end_d - int((train_end_d - train_start_d + 1) * val_frac) + 1
        val_sql = f"""
            SELECT {', '.join(['id', 'd_num', 'sales'] + self.feature_cols)}
            FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
            WHERE d_num BETWEEN {val_start_d} AND {train_end_d}
            ORDER BY d_num, id
        """
        val_df = con.execute(val_sql).fetchdf()
        log.info("  Validation set: %d rows from d_%d to d_%d", len(val_df), val_start_d, train_end_d)

        # Ensure categorical dtype for validation data
        for c in self.categorical_cols:
            if c in val_df.columns:
                val_df[c] = val_df[c].astype('category')

        X_val = val_df[self.feature_cols]
        y_val = val_df['sales'].values

        # Resume handling
        if init_model_path is not None and Path(init_model_path).exists():
            import lightgbm as _lgb
            self.model = _lgb.Booster(model_file=str(init_model_path))
            log.info("  Resumed model loaded from %s", init_model_path)

        # Step 3: Train incrementally chunk by chunk using init_model
        total_train_rows = 0
        seen_ids = set()
        chunk_num = 0

        # Precompute chunk list
        chunks = []
        for cs in range(train_start_d, val_start_d, self.chunk_days):
            ce = min(cs + self.chunk_days - 1, val_start_d - 1)
            chunks.append((cs, ce))

        # Skip already completed
        start_idx = resume_chunk_count
        if start_idx > 0:
            log.info("  Resuming: skipping %d already-completed chunks", start_idx)

        for idx in range(start_idx, len(chunks)):
            chunk_start, chunk_end = chunks[idx]
            chunk_num = idx + 1

            chunk_sql = f"""
                SELECT {', '.join(['id', 'd_num', 'sales'] + self.feature_cols)}
                FROM read_parquet('data/processed/sales_features_rebuilt.parquet')
                WHERE d_num BETWEEN {chunk_start} AND {chunk_end}
                ORDER BY d_num, id
            """
            chunk_df = con.execute(chunk_sql).fetchdf()

            if len(chunk_df) > self.max_rows_per_chunk:
                chunk_df = self._stratified_sample(chunk_df, self.max_rows_per_chunk)

            total_train_rows += len(chunk_df)
            seen_ids.update(chunk_df['id'].unique())
            log.info("  Chunk %d (d_%d-d_%d): %d rows (cumulative: %d, unique IDs: %d)",
                     chunk_num, chunk_start, chunk_end, len(chunk_df), total_train_rows, len(seen_ids))

            chunk_df = chunk_df.sort_values('d_num')
            X_chunk = chunk_df[self.feature_cols]
            y_chunk = chunk_df['sales'].values

            for c in self.categorical_cols:
                if c in X_chunk.columns:
                    X_chunk[c] = X_chunk[c].astype('category')

            val_data = lgb.Dataset(X_val, label=y_val, categorical_feature=self.categorical_cols, free_raw_data=False)
            chunk_data = lgb.Dataset(X_chunk, label=y_chunk, categorical_feature=self.categorical_cols, free_raw_data=False)

            if self.model is None:
                log.info("  Training initial model on chunk %d...", chunk_num)
                self.model = lgb.train(
                    self.params, chunk_data, num_boost_round=num_boost_round,
                    valid_sets=[val_data],
                    callbacks=[lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                               lgb.log_evaluation(period=200)],
                )
            else:
                log.info("  Continuing training on chunk %d (init_model)...", chunk_num)
                self.model = lgb.train(
                    self.params, chunk_data, num_boost_round=num_boost_round,
                    init_model=self.model, valid_sets=[val_data],
                    callbacks=[lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                               lgb.log_evaluation(period=200)],
                )

            self.best_iteration = self.model.best_iteration

            # Save booster to temp file for checkpoint
            tmp_booster = None
            try:
                import tempfile
                fd, tmp_booster = tempfile.mkstemp(suffix=".txt")
                os.close(fd)
                self.model.save_model(tmp_booster)
            except Exception:
                tmp_booster = None

            # Checkpoint callback
            if checkpoint_callback is not None:
                try:
                    checkpoint_callback(
                        chunk_num=chunk_num,
                        chunk_start=chunk_start,
                        chunk_end=chunk_end,
                        cumulative_rows=total_train_rows,
                        unique_ids=len(seen_ids),
                        booster_path=tmp_booster,
                    )
                except Exception as e:
                    log.warning("Checkpoint callback failed: %s", e)

            if tmp_booster and os.path.exists(tmp_booster):
                try:
                    os.remove(tmp_booster)
                except OSError:
                    pass

            del chunk_df, chunk_data, X_chunk, y_chunk
            gc.collect()

        self.training_coverage['unique_ids_contributing'] = len(seen_ids)
        self.training_coverage['total_train_rows'] = total_train_rows
        self.training_coverage['coverage_pct'] = 100.0 * len(seen_ids) / len(all_ids) if all_ids else 0
        self.training_coverage['n_chunks'] = chunk_num

        log.info("  Training coverage: %d / %d item-stores (%.1f%%)",
                 len(seen_ids), len(all_ids), self.training_coverage['coverage_pct'])
        log.info("  Global LightGBM training complete. Best iteration: %d", self.best_iteration)

        return self

    def _stratified_sample(self, df: pd.DataFrame, n_samples: int) -> pd.DataFrame:
        """Stratified sample by store_id and cat_id to maintain representation."""
        if 'store_id' not in df.columns or 'cat_id' not in df.columns:
            return df.sample(n=min(len(df), n_samples), random_state=self.random_state)

        n_groups = df['store_id'].nunique() * df['cat_id'].nunique()
        per_group = max(1, n_samples // n_groups)

        # Use list comprehension to preserve groupby columns (group_keys=False drops them)
        sampled = pd.concat([
            g.sample(n=min(len(g), per_group), random_state=self.random_state)
            for _, g in df.groupby(['store_id', 'cat_id'])
        ], ignore_index=True)
        return sampled.sample(n=min(len(sampled), n_samples), random_state=self.random_state) if len(sampled) > n_samples else sampled

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Predict on a DataFrame."""
        if self.model is None:
            return np.zeros(len(df), dtype=float)
        X = df[self.feature_cols].copy()
        for c in self.categorical_cols:
            if c in X.columns:
                X[c] = X[c].astype('category')
        return np.maximum(self.model.predict(X, num_iteration=self.best_iteration), 0.0)

    def get_coverage_report(self) -> Dict:
        """Return training coverage statistics."""
        return self.training_coverage


# ----------------------------------------------------------------------------
# Aggregated Level Models (Approach B: Direct Aggregated Forecasting)
# ----------------------------------------------------------------------------
class AggregatedLightGBMModel:
    """
    LightGBM model trained directly on aggregated historical series (L1/L2/L4).
    This is Approach B: forecast at the aggregated level directly.
    """

    def __init__(self, params: Optional[Dict] = None, random_state: int = 42):
        default_params = {
            'objective': 'regression',
            'metric': 'mae',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.8,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'min_child_samples': 10,  # smaller for fewer aggregated series
            'verbose': -1,
            'nthread': 4,
            'seed': random_state,
        }
        self.params = default_params if params is None else {**default_params, **params}
        self.model: Optional[lgb.Booster] = None
        self.feature_cols: List[str] = []
        self.categorical_cols: List[str] = []
        self.best_iteration: Optional[int] = None
        self.level: str = ''  # 'L1', 'L2', 'L4'

    def fit(self, df: pd.DataFrame, feature_cols: List[str], categorical_cols: List[str],
            val_frac: float = 0.1, num_boost_round: int = 500,
            early_stopping_rounds: int = 50, level: str = 'L1'):
        """
        Train on aggregated data.
        """
        self.level = level
        self.feature_cols = list(feature_cols)
        self.categorical_cols = [c for c in categorical_cols if c in feature_cols]

        if df.empty:
            log.warning("AggregatedLightGBM (%s) fit: empty training DataFrame.", self.level)
            return self

        df = df.sort_values('d_num')
        n_val = max(1, int(len(df) * val_frac))
        split_idx = len(df) - n_val
        train_df = df.iloc[:split_idx].copy()
        val_df = df.iloc[split_idx:].copy()

        X_train = train_df[self.feature_cols]
        y_train = train_df['sales'].values
        X_val = val_df[self.feature_cols]
        y_val = val_df['sales'].values

        for c in self.categorical_cols:
            if c in X_train.columns:
                X_train[c] = X_train[c].astype('category')
            if c in X_val.columns:
                X_val[c] = X_val[c].astype('category')

        train_data = lgb.Dataset(X_train, label=y_train, categorical_feature=self.categorical_cols)
        val_data = lgb.Dataset(X_val, label=y_val, reference=train_data,
                               categorical_feature=self.categorical_cols)

        log.info("AggregatedLightGBM (%s): %d train, %d val, %d features",
                 self.level, len(train_df), len(val_df), len(self.feature_cols))

        self.model = lgb.train(
            self.params,
            train_data,
            num_boost_round=num_boost_round,
            valid_sets=[val_data],
            callbacks=[
                lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                lgb.log_evaluation(period=100),
            ],
        )
        self.best_iteration = self.model.best_iteration
        log.info("AggregatedLightGBM (%s): best iteration %d", self.level, self.best_iteration)
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        if self.model is None:
            return np.zeros(len(df), dtype=float)
        X = df[self.feature_cols].copy()
        for c in self.categorical_cols:
            if c in X.columns:
                X[c] = X[c].astype('category')
        return np.maximum(self.model.predict(X, num_iteration=self.best_iteration), 0.0)


class AggregatedQuantileLightGBMModel:
    """
    Quantile LightGBM for aggregated levels (L1/L2/L4).
    """

    def __init__(self, alphas: List[float] = None, params: Optional[Dict] = None,
                 random_state: int = 42):
        self.alphas = alphas if alphas is not None else [0.1, 0.5, 0.9]
        self.models: Dict[float, lgb.Booster] = {}
        self.feature_cols: List[str] = []
        self.categorical_cols: List[str] = []
        self.best_iterations: Dict[float, int] = {}
        self.level: str = ''

        default_params = {
            'objective': 'quantile',
            'metric': 'quantile',
            'boosting_type': 'gbdt',
            'num_leaves': 31,
            'learning_rate': 0.05,
            'feature_fraction': 0.8,
            'bagging_fraction': 0.8,
            'bagging_freq': 5,
            'min_child_samples': 10,
            'verbose': -1,
            'nthread': 4,
            'seed': random_state,
        }
        self.base_params = default_params if params is None else {**default_params, **params}

    def fit(self, df: pd.DataFrame, feature_cols: List[str], categorical_cols: List[str],
            val_frac: float = 0.1, num_boost_round: int = 500,
            early_stopping_rounds: int = 50, level: str = 'L1'):
        self.level = level
        self.feature_cols = list(feature_cols)
        self.categorical_cols = [c for c in categorical_cols if c in feature_cols]

        if df.empty:
            log.warning("AggregatedQuantileLightGBM (%s) fit: empty training DataFrame.", self.level)
            return self

        df = df.sort_values('d_num')
        n_val = max(1, int(len(df) * val_frac))
        split_idx = len(df) - n_val
        train_df = df.iloc[:split_idx].copy()
        val_df = df.iloc[split_idx:].copy()

        X_train = train_df[self.feature_cols]
        X_val = val_df[self.feature_cols]

        for c in self.categorical_cols:
            if c in X_train.columns:
                X_train[c] = X_train[c].astype('category')
            if c in X_val.columns:
                X_val[c] = X_val[c].astype('category')

        for alpha in self.alphas:
            log.info("AggregatedQuantileLightGBM (%s): alpha=%.1f", self.level, alpha)
            params = {**self.base_params, 'alpha': alpha}

            y_train = train_df['sales'].values
            y_val = val_df['sales'].values

            train_data = lgb.Dataset(X_train, label=y_train, categorical_feature=self.categorical_cols)
            val_data = lgb.Dataset(X_val, label=y_val, reference=train_data,
                                   categorical_feature=self.categorical_cols)

            model = lgb.train(
                params,
                train_data,
                num_boost_round=num_boost_round,
                valid_sets=[val_data],
                callbacks=[
                    lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False),
                    lgb.log_evaluation(period=100),
                ],
            )

            self.models[alpha] = model
            self.best_iterations[alpha] = model.best_iteration

        return self

    def predict(self, df: pd.DataFrame) -> Dict[float, np.ndarray]:
        if not self.models:
            return {alpha: np.zeros(len(df), dtype=float) for alpha in self.alphas}

        X = df[self.feature_cols].copy()
        for c in self.categorical_cols:
            if c in X.columns:
                X[c] = X[c].astype('category')

        predictions = {}
        for alpha in self.alphas:
            model = self.models[alpha]
            pred = model.predict(X, num_iteration=self.best_iterations[alpha])
            predictions[alpha] = np.maximum(pred, 0.0)

        return predictions


# ----------------------------------------------------------------------------
# Bottom-Up Aggregation Helper (Approach A)
# ----------------------------------------------------------------------------
def bottom_up_aggregate(l3_forecasts: pd.DataFrame, group_cols: List[str],
                        value_col: str = 'sales_pred') -> pd.DataFrame:
    """
    Aggregate L3 (item-store) forecasts up to higher levels (Approach A).

    Parameters
    ----------
    l3_forecasts : pd.DataFrame
        Forecasts at item-store level with columns including 'id', 'd_num', 'sales_pred',
        and grouping columns (store_id, dept_id, cat_id).
    group_cols : list of str
        Columns to group by (e.g., ['store_id', 'dept_id', 'd_num'] for L1).
    value_col : str
        Column to aggregate (default 'sales_pred').

    Returns
    -------
    pd.DataFrame
        Aggregated forecasts at the target level.
    """
    agg_df = l3_forecasts.groupby(group_cols, as_index=False)[value_col].sum()
    return agg_df


def middle_out_reconcile(l3_forecasts: pd.DataFrame, l1_forecasts: pd.DataFrame,
                         l2_forecasts: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Simple middle-out reconciliation: adjust L3 forecasts so their sums match
    L1 and L2 direct forecasts proportionally. Returns reconciled L3, L1, L2.

    This is a placeholder for more sophisticated reconciliation (e.g., MinTrace).
    """
    # For now, return originals - full reconciliation in Phase 3
    return l3_forecasts, l1_forecasts, l2_forecasts


# ----------------------------------------------------------------------------
# Model registry & helpers
# ----------------------------------------------------------------------------
def get_all_models() -> Dict[str, object]:
    """Return a dict of all available models keyed by name."""
    return {
        'naive': NaiveModel(),
        'seasonal_naive_7': SeasonalNaiveModel(season_length=7),
        'seasonal_naive_28': SeasonalNaiveModel(season_length=28),
        'moving_average_7': MovingAverageModel(window=7),
        'moving_average_28': MovingAverageModel(window=28),
        'ets': ETSModel(alpha=0.3),
        'croston': CrostonModel(alpha_demand=0.1, alpha_interval=0.1),
        'lightgbm': LightGBMModel(),
    }


def get_quantile_models() -> Dict[str, object]:
    """Return a dict of quantile models keyed by name."""
    return {
        'quantile_lightgbm': QuantileLightGBMModel(),
    }


def get_aggregated_models() -> Dict[str, object]:
    """Return a dict of aggregated level models keyed by name."""
    return {
        'aggregated_lightgbm': AggregatedLightGBMModel(),
        'aggregated_quantile_lightgbm': AggregatedQuantileLightGBMModel(),
    }


def save_model(model_obj: object, name: str) -> Path:
    """Save a fitted model object to models/ via pickle."""
    path = MODELS_DIR / f"{name}.pkl"
    with open(path, 'wb') as f:
        pickle.dump(model_obj, f)
    log.info("Saved model: %s", path)
    return path


def load_model(name: str) -> object:
    """Load a fitted model object from models/."""
    path = MODELS_DIR / f"{name}.pkl"
    with open(path, 'rb') as f:
        obj = pickle.load(f)
    log.info("Loaded model: %s", path)
    return obj


def save_lightgbm_native(model_obj: LightGBMModel, name: str) -> Path:
    """Save LightGBM booster in native format alongside the pickle."""
    if model_obj.model is None:
        return Path()
    path = MODELS_DIR / f"{name}_booster.txt"
    model_obj.model.save_model(str(path))
    log.info("Saved LightGBM native model: %s", path)
    return path


def save_quantile_lightgbm_native(model_obj: QuantileLightGBMModel, name: str) -> List[Path]:
    """Save all quantile LightGBM boosters in native format."""
    paths = []
    if not model_obj.models:
        return paths
    for alpha in model_obj.alphas:
        if alpha in model_obj.models:
            path = MODELS_DIR / f"{name}_q{int(alpha*100):02d}_booster.txt"
            model_obj.models[alpha].save_model(str(path))
            paths.append(path)
    log.info("Saved Quantile LightGBM native models: %d files", len(paths))
    return paths


def save_aggregated_lightgbm_native(model_obj: AggregatedLightGBMModel, name: str) -> Path:
    """Save aggregated LightGBM booster in native format."""
    if model_obj.model is None:
        return Path()
    path = MODELS_DIR / f"{name}_booster.txt"
    model_obj.model.save_model(str(path))
    log.info("Saved Aggregated LightGBM native model: %s", path)
    return path
