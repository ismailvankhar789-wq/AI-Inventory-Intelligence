"""
Stage 4: Forecasting Data Preparation
AI-Powered Inventory & Demand Intelligence System

Handles loading, feature preparation, and forecast feature generation
for the demand forecasting pipeline. All operations are leakage-free
and memory-efficient (no full dataset load into Pandas).

Key design decisions:
- Uses DuckDB to query the verified Stage 2 Parquet file directly,
  avoiding loading all 58M rows into memory.
- All features are leakage-free: computed at time t using only info up to t-1
  (shift-before-roll, as engineered in Stage 2).
- 'is_zero' is EXCLUDED from features because it depends on current-day sales
  (the target variable) — using it would leak the answer.
- Item-stores are sampled for LightGBM training to fit within 8 GB RAM.
- Recursive forecasting generates future lag/rolling features day by day,
  using predicted values where actuals are not yet available.
"""

import gc
from collections import deque
from pathlib import Path
from typing import Optional, List, Dict, Tuple

import numpy as np
import pandas as pd
import duckdb

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "processed"
FORECAST_DIR = DATA_DIR / "forecasting"
SOURCE_PARQUET = DATA_DIR / "sales_features_rebuilt.parquet"
CHUNKS_GLOB = str(DATA_DIR / "chunks_rebuild" / "chunk_*.parquet")
RAW_DIR = ROOT / "data" / "raw"
CALENDAR_PATH = RAW_DIR / "calendar.csv"
PRICES_PATH = RAW_DIR / "sell_prices.csv"

# Aggregated history Parquet files (from Phase 1 aggregation)
AGG_L1_PATH = FORECAST_DIR / "aggregated_history_l1_store_dept.parquet"
AGG_L2_PATH = FORECAST_DIR / "aggregated_history_l2_store_cat.parquet"
AGG_NAT_DEPT_PATH = FORECAST_DIR / "aggregated_history_national_dept.parquet"
AGG_NAT_CAT_PATH = FORECAST_DIR / "aggregated_history_national_cat.parquet"
AGG_STORE_WIDE_PATH = FORECAST_DIR / "aggregated_history_store_wide.parquet"

FORECAST_DIR.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# Date configuration
# ----------------------------------------------------------------------------
LAST_D_NUM = 1913          # Last observed sales day (2016-04-24)
FORECAST_HORIZON = 28      # 28-day forecast horizon (M5 standard)
FORECAST_START_D = LAST_D_NUM + 1   # d_1914 -> 2016-04-25
FORECAST_END_D = LAST_D_NUM + FORECAST_HORIZON  # d_1941 -> 2016-05-22

# ----------------------------------------------------------------------------
# Feature columns (all leakage-free: computed using only info up to t-1)
# NOTE: 'is_zero' is EXCLUDED because it equals (sales[t]==0) — the target.
# NOTE: 'sales_growth' can be inf if sales[t-8]==0; pipeline replaces inf with 0.
# ----------------------------------------------------------------------------
FEATURE_COLS = [
    'sales_lag_1', 'sales_lag_7', 'sales_lag_28',
    'rolling_mean_7', 'rolling_mean_28', 'rolling_std_7', 'rolling_std_28',
    'sales_growth', 'zero_freq',
    'price_change', 'price_pct_change', 'price_rolling_mean_4', 'price_rolling_std_4',
    'sell_price',
    'wday', 'month', 'year', 'quarter',
    'is_weekend', 'is_month_start', 'is_month_end',
    'has_event', 'snap',
    'event_type_1', 'event_type_2',
    'cat_id', 'dept_id', 'store_id',
]

CATEGORICAL_FEATURES = ['event_type_1', 'event_type_2', 'cat_id', 'dept_id', 'store_id']
NUMERIC_FEATURES = [c for c in FEATURE_COLS if c not in CATEGORICAL_FEATURES]

# Columns needed for target + identifiers
TARGET_COL = 'sales'
ID_COLS = ['id', 'item_id', 'store_id', 'cat_id', 'dept_id']

# ----------------------------------------------------------------------------
# DuckDB connection
# ----------------------------------------------------------------------------
def get_con():
    """Create a DuckDB connection configured for 8 GB RAM."""
    con = duckdb.connect()
    con.execute("PRAGMA memory_limit='4GB'")
    con.execute("PRAGMA threads=4")
    return con


# ----------------------------------------------------------------------------
# Calendar and price loading
# ----------------------------------------------------------------------------
def _enrich_calendar(cal: pd.DataFrame) -> pd.DataFrame:
    """Derive forecasting-relevant columns from raw calendar fields."""
    cal = cal.copy()
    cal['date'] = pd.to_datetime(cal['date'])
    cal['d_num'] = cal['d'].str.replace('d_', '').astype(int)
    cal['quarter'] = cal['month'].apply(lambda m: (m - 1) // 3 + 1)
    cal['is_weekend'] = cal['wday'].isin([6, 7]).astype(int)  # Saturday=6, Sunday=7
    cal['is_month_start'] = cal['date'].dt.is_month_start.astype(int)
    cal['is_month_end'] = cal['date'].dt.is_month_end.astype(int)
    cal['has_event'] = cal[['event_type_1', 'event_type_2']].notna().any(axis=1).astype(int)
    # snap column per store is resolved at feature-generation time via snap_for_store()
    return cal


def load_calendar_future() -> pd.DataFrame:
    """Load calendar rows for forecast dates (d_1914 onwards), enriched with derived cols."""
    cal = pd.read_csv(CALENDAR_PATH)
    cal = _enrich_calendar(cal)
    future = cal[cal['d_num'] >= FORECAST_START_D].copy()
    future = future.reset_index(drop=True)
    return future


def load_calendar_full() -> pd.DataFrame:
    """Load the full calendar (small file, ~1,969 rows), enriched with derived cols."""
    cal = pd.read_csv(CALENDAR_PATH)
    cal = _enrich_calendar(cal)
    return cal


def load_prices() -> pd.DataFrame:
    """Load full sell price data (~6.8M rows, fits in memory)."""
    prices = pd.read_csv(PRICES_PATH, usecols=['store_id', 'item_id', 'wm_yr_wk', 'sell_price'])
    return prices


def get_price_lookup(prices: pd.DataFrame) -> Dict[Tuple[str, str, int], float]:
    """Build a lookup dict: (store_id, item_id, wm_yr_wk) -> sell_price."""
    lookup = {}
    for _, row in prices.iterrows():
        lookup[(str(row['store_id']), str(row['item_id']), int(row['wm_yr_wk']))] = float(row['sell_price'])
    return lookup


# ----------------------------------------------------------------------------
# ID management
# ----------------------------------------------------------------------------
def get_all_ids(con) -> List[str]:
    """Get all unique item-store ids from the source Parquet."""
    rows = con.execute(f"SELECT DISTINCT id FROM read_parquet('{SOURCE_PARQUET}') ORDER BY id").fetchall()
    return [r[0] for r in rows]


def sample_ids(con, n: int = 4000, seed: int = 42) -> List[str]:
    """Sample n item-store ids stratified by store and category for training."""
    rows = con.execute(f"""
        SELECT DISTINCT id, store_id, cat_id
        FROM read_parquet('{SOURCE_PARQUET}')
    """).fetchall()
    id_df = pd.DataFrame(rows, columns=['id', 'store_id', 'cat_id'])

    n_groups = id_df['store_id'].nunique() * id_df['cat_id'].nunique()
    per_group = max(1, n // n_groups)

    sampled = id_df.groupby(['store_id', 'cat_id'], group_keys=False).apply(
        lambda g: g.sample(n=min(len(g), per_group), random_state=seed)
    )
    return sampled['id'].tolist()


# ----------------------------------------------------------------------------
# Training data loading
# ----------------------------------------------------------------------------
def load_training_data(con, start_d: int, end_d: int,
                       id_batch: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Load features and target for training dates [start_d, end_d].

    Target: sales[t] (current day's sales)
    Features: all leakage-free features computed at time t (using info up to t-1).
    This is a 1-day-ahead forecasting setup: given the state at t, predict sales[t].

    If id_batch is provided, only load those item-stores (for memory-efficient sampling).
    """
    where = f"d_num BETWEEN {start_d} AND {end_d}"
    if id_batch is not None:
        id_list = ",".join(f"'{i}'" for i in id_batch)
        where += f" AND id IN ({id_list})"

    select_cols = ", ".join(ID_COLS + FEATURE_COLS + [TARGET_COL, 'd_num', 'date'])
    sql = f"""
    SELECT {select_cols}
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE {where}
    """
    df = con.execute(sql).fetchdf()
    return df


def load_last_actual_sales(con, id_list: List[str], window_days: int = 28) -> pd.DataFrame:
    """
    Load actual sales for the last `window_days` days before the forecast period,
    for seeding recursive forecasting.

    Returns DataFrame with columns: id, d_num, sales
    """
    start_d = LAST_D_NUM - window_days + 1
    id_str = ",".join(f"'{i}'" for i in id_list)
    sql = f"""
    SELECT id, d_num, sales
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE d_num BETWEEN {start_d} AND {LAST_D_NUM}
    AND id IN ({id_str})
    ORDER BY id, d_num
    """
    df = con.execute(sql).fetchdf()
    return df


def load_last_actual_features(con, id_list: List[str]) -> pd.DataFrame:
    """
    Load all features at the last actual date (d_1913) for each id.
    Used to inspect the state at the start of forecasting.
    """
    id_str = ",".join(f"'{i}'" for i in id_list)
    select_cols = ", ".join(['id', 'sales', 'd_num', 'date', 'wm_yr_wk', 'sell_price'] + FEATURE_COLS)
    sql = f"""
    SELECT {select_cols}
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE d_num = {LAST_D_NUM}
    AND id IN ({id_str})
    """
    df = con.execute(sql).fetchdf()
    return df


# ----------------------------------------------------------------------------
# Recursive forecast feature generation
# ----------------------------------------------------------------------------
class SalesBuffer:
    """
    Maintains a rolling buffer of recent sales (actual + predicted) per item-store,
    used to generate lag and rolling features for future dates during recursive
    multi-step forecasting.
    """

    def __init__(self, id_list: List[str], initial_sales: Dict[str, List[float]]):
        """
        Parameters
        ----------
        id_list : list of str
            Item-store ids.
        initial_sales : dict
            id -> list of sales values, oldest first. Should cover at least
            the last 28 days (for lag_28 and rolling_28).
        """
        self.buffers: Dict[str, deque] = {}
        for id_ in id_list:
            sales = initial_sales.get(id_, [])
            # Keep only the last 28 values (enough for lag_28 and rolling_28)
            self.buffers[id_] = deque(sales[-28:], maxlen=28)

    def get_features(self, id_: str) -> Dict[str, float]:
        """Compute lag and rolling features for an item-store from its buffer."""
        buf = list(self.buffers[id_])
        n = len(buf)

        if n == 0:
            return {
                'sales_lag_1': 0.0, 'sales_lag_7': 0.0, 'sales_lag_28': 0.0,
                'rolling_mean_7': 0.0, 'rolling_mean_28': 0.0,
                'rolling_std_7': 0.0, 'rolling_std_28': 0.0,
                'sales_growth': 0.0, 'zero_freq': 0.0,
            }

        lag_1 = buf[-1]
        lag_7 = buf[-7] if n >= 7 else buf[0]
        lag_28 = buf[-28] if n >= 28 else buf[0]

        recent_7 = buf[-7:]
        recent_28 = buf[-28:]
        mean_7 = float(np.mean(recent_7))
        mean_28 = float(np.mean(recent_28))
        std_7 = float(np.std(recent_7)) if len(recent_7) > 1 else 0.0
        std_28 = float(np.std(recent_28)) if len(recent_28) > 1 else 0.0

        # sales_growth: (sales[t-1] - sales[t-8]) / sales[t-8]
        if n >= 8 and buf[-8] > 0:
            sales_growth = (buf[-1] - buf[-8]) / buf[-8]
        else:
            sales_growth = 0.0

        # zero_freq: frequency of zero sales in the buffer (approximation of expanding mean)
        zero_freq = float(np.mean([s == 0 for s in buf]))

        return {
            'sales_lag_1': float(lag_1),
            'sales_lag_7': float(lag_7),
            'sales_lag_28': float(lag_28),
            'rolling_mean_7': mean_7,
            'rolling_mean_28': mean_28,
            'rolling_std_7': std_7,
            'rolling_std_28': std_28,
            'sales_growth': float(sales_growth),
            'zero_freq': zero_freq,
        }

    def push(self, id_: str, sales_value: float):
        """Append a new sales value (actual or predicted) to the buffer."""
        self.buffers[id_].append(float(sales_value))


def snap_for_store(cal_row: pd.Series, store_id: str) -> int:
    """Resolve the SNAP flag for a specific store from snap_CA/snap_TX/snap_WI cols."""
    state = store_id.split('_')[0] if store_id else ''
    col = f'snap_{state}'
    val = cal_row.get(col, 0) if col in cal_row.index else 0
    if pd.isna(val):
        return 0
    return int(val)


def generate_forecast_feature_row(id_: str, buffer: SalesBuffer,
                                  cal_row: pd.Series,
                                  price_lookup: Dict[Tuple[str, str, int], float],
                                  item_id: str, store_id: str, cat_id: str, dept_id: str,
                                  wm_yr_wk_map: Dict[int, int]) -> Dict:
    """
    Generate a single feature row for forecasting a specific (id, date).

    Parameters
    ----------
    id_ : str
        Item-store id.
    buffer : SalesBuffer
        Rolling sales buffer for lag/rolling features.
    cal_row : pd.Series
        Calendar row for the forecast date.
    price_lookup : dict
        (store_id, item_id, wm_yr_wk) -> sell_price.
    item_id, store_id, cat_id, dept_id : str
        Item-store attributes (constant over time).
    wm_yr_wk_map : dict
        d_num -> wm_yr_wk mapping for looking up the week of the forecast date.

    Returns
    -------
    dict
        Feature dictionary ready for model prediction.
    """
    d_num = int(cal_row['d_num'])
    wm_yr_wk = int(cal_row['wm_yr_wk'])

    # Lag/rolling features from buffer
    lag_feat = buffer.get_features(id_)

    # Price: lookup by (store, item, week); fall back to 0 if missing
    sell_price = price_lookup.get((store_id, item_id, wm_yr_wk), np.nan)

    # Price change / pct change: we don't have the prior week's price in the
    # buffer easily, so use 0 for price_change and price_pct_change during
    # forecasting. price_rolling stats also default to 0.
    # This is a conservative assumption (no price change info for future).
    row = {
        'id': id_,
        'item_id': item_id,
        'store_id': store_id,
        'cat_id': cat_id,
        'dept_id': dept_id,
        'd_num': d_num,
        'date': cal_row['date'],
        'wm_yr_wk': wm_yr_wk,
        **lag_feat,
        'sales_growth': lag_feat['sales_growth'],
        'zero_freq': lag_feat['zero_freq'],
        'price_change': 0.0,
        'price_pct_change': 0.0,
        'price_rolling_mean_4': sell_price if not np.isnan(sell_price) else 0.0,
        'price_rolling_std_4': 0.0,
        'sell_price': sell_price if not np.isnan(sell_price) else 0.0,
        'wday': int(cal_row['wday']),
        'month': int(cal_row['month']),
        'year': int(cal_row['year']),
        'quarter': int(cal_row['quarter']),
        'is_weekend': int(cal_row['is_weekend']),
        'is_month_start': int(cal_row['is_month_start']),
        'is_month_end': int(cal_row['is_month_end']),
        'has_event': int(cal_row['has_event']),
        'snap': snap_for_store(cal_row, store_id),
        'event_type_1': str(cal_row.get('event_type_1', 'None')) if pd.notna(cal_row.get('event_type_1')) else 'None',
        'event_type_2': str(cal_row.get('event_type_2', 'None')) if pd.notna(cal_row.get('event_type_2')) else 'None',
    }
    return row


def build_forecast_features_df(rows: List[Dict]) -> pd.DataFrame:
    """Convert a list of feature dicts to a DataFrame with correct dtypes."""
    df = pd.DataFrame(rows)
    # Fill NaN sell_price with 0
    df['sell_price'] = df['sell_price'].fillna(0.0)
    df['price_rolling_mean_4'] = df['price_rolling_mean_4'].fillna(0.0)
    # Categorical features
    for col in CATEGORICAL_FEATURES:
        df[col] = df[col].astype('category')
    return df


# ----------------------------------------------------------------------------
# Backtesting data preparation
# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
# Multi-horizon backtesting windows
# ----------------------------------------------------------------------------
HORIZONS = {
    'H4': 28,   # 4 weeks
    'H8': 56,   # 8 weeks
    'H12': 84,  # 12 weeks
    'H24': 168, # 24 weeks
}


def prepare_backtest_windows():
    """
    Define rolling-origin backtesting windows for multi-horizon evaluation.

    Returns
    -------
    list of dict
        Each dict has: train_start, train_end, test_start, test_end, label, horizon
    """
    windows = [
        {
            'label': 'window_1',
            'train_start': 1,
            'train_end': 1857,
            'test_start': 1858,
            'test_end': 1885,
            'horizon': 28,  # H4
            'description': 'Train d_1-d_1857, forecast d_1858-d_1885 (H4)',
        },
        {
            'label': 'window_2',
            'train_start': 1,
            'train_end': 1885,
            'test_start': 1886,
            'test_end': 1913,
            'horizon': 28,  # H4
            'description': 'Train d_1-d_1885, forecast d_1886-d_1913 (H4)',
        },
    ]
    return windows


def get_horizon_test_end(test_start: int, horizon: int) -> int:
    """Calculate test end day for a given horizon."""
    return test_start + horizon - 1


def prepare_multi_horizon_backtest_windows():
    """
    Define rolling-origin backtesting windows for all horizons (H4, H8, H12, H24).

    Returns
    -------
    list of dict
        Each dict has: train_start, train_end, test_start, test_end, label, horizon
    """
    windows = []
    for window_config in prepare_backtest_windows():
        base_train_start = window_config['train_start']
        base_train_end = window_config['train_end']
        base_test_start = window_config['test_start']

        for horizon_name, horizon_days in HORIZONS.items():
            test_end = get_horizon_test_end(base_test_start, horizon_days)
            # Cap at LAST_D_NUM (1913) - we can't evaluate beyond available data
            test_end = min(test_end, LAST_D_NUM)

            if test_end >= base_test_start:
                windows.append({
                    'label': f"{window_config['label']}_{horizon_name}",
                    'train_start': base_train_start,
                    'train_end': base_train_end,
                    'test_start': base_test_start,
                    'test_end': test_end,
                    'horizon': horizon_days,
                    'horizon_name': horizon_name,
                    'description': f"Train d_{base_train_start}-d_{base_train_end}, forecast d_{base_test_start}-d_{test_end} ({horizon_name})",
                })
    return windows


# ----------------------------------------------------------------------------
# Aggregated data loading functions
# ----------------------------------------------------------------------------
def load_aggregated_history(parquet_path: Path, id_cols: List[str] = None) -> pd.DataFrame:
    """
    Load aggregated historical data from Parquet file.

    Parameters
    ----------
    parquet_path : Path
        Path to the aggregated Parquet file.
    id_cols : list of str, optional
        Columns to use as identifiers (e.g., ['store_id', 'dept_id'] for L1).

    Returns
    -------
    pd.DataFrame
        Aggregated historical data with d_num, sales, and identifier columns.
    """
    if not parquet_path.exists():
        raise FileNotFoundError(f"Aggregated history file not found: {parquet_path}")

    df = pd.read_parquet(parquet_path)
    # Ensure d_num is int
    if 'd_num' in df.columns:
        df['d_num'] = df['d_num'].astype(int)
    return df


def load_l1_history() -> pd.DataFrame:
    """Load L1 (Store x Department) aggregated history."""
    return load_aggregated_history(AGG_L1_PATH)


def load_l2_history() -> pd.DataFrame:
    """Load L2 (Store x Category) aggregated history."""
    return load_aggregated_history(AGG_L2_PATH)


def load_national_dept_history() -> pd.DataFrame:
    """Load National Department aggregated history."""
    return load_aggregated_history(AGG_NAT_DEPT_PATH)


def load_national_cat_history() -> pd.DataFrame:
    """Load National Category aggregated history."""
    return load_aggregated_history(AGG_NAT_CAT_PATH)


def load_store_wide_history() -> pd.DataFrame:
    """Load Store-wide aggregated history."""
    return load_aggregated_history(AGG_STORE_WIDE_PATH)


# ----------------------------------------------------------------------------
# Aggregated feature engineering
# ----------------------------------------------------------------------------
AGG_FEATURE_COLS = [
    'sales_lag_1', 'sales_lag_7', 'sales_lag_28',
    'rolling_mean_7', 'rolling_mean_28', 'rolling_std_7', 'rolling_std_28',
    'sales_growth', 'zero_freq',
    'mean_price_lag_1', 'mean_price_lag_7', 'mean_price_rolling_mean_4',
    'wday', 'month', 'year', 'quarter',
    'is_weekend', 'is_month_start', 'is_month_end',
    'has_event', 'snap',
    'event_type_1', 'event_type_2',
]

AGG_CATEGORICAL_FEATURES = ['event_type_1', 'event_type_2']
AGG_NUMERIC_FEATURES = [c for c in AGG_FEATURE_COLS if c not in AGG_CATEGORICAL_FEATURES]


def build_aggregated_features(
    df: pd.DataFrame,
    id_cols: List[str],
    price_col: str = 'mean_price',
    max_lag: int = 28
) -> pd.DataFrame:
    """
    Build leakage-free features for aggregated series.

    Parameters
    ----------
    df : pd.DataFrame
        Aggregated history with columns: id_cols + ['d_num', 'date', 'sales', price_col]
    id_cols : list of str
        Columns identifying the series (e.g., ['store_id', 'dept_id'] for L1).
    price_col : str
        Name of the price column in the aggregated data.
    max_lag : int
        Maximum lag to compute (default 28 for lag_28 and rolling_28).

    Returns
    -------
    pd.DataFrame
        DataFrame with features added (shift-before-roll, leakage-free).
    """
    df = df.copy()
    df = df.sort_values(id_cols + ['d_num']).reset_index(drop=True)

    # Create a combined ID for groupby
    if len(id_cols) == 1:
        df['_series_id'] = df[id_cols[0]].astype(str)
    else:
        df['_series_id'] = df[id_cols].astype(str).agg('_'.join, axis=1)

    # --- Lag features (shift before roll - leakage free) ---
    for lag in [1, 7, 28]:
        df[f'sales_lag_{lag}'] = df.groupby('_series_id')['sales'].shift(lag)

    # Price lags
    if price_col in df.columns:
        df['mean_price_lag_1'] = df.groupby('_series_id')[price_col].shift(1)
        df['mean_price_lag_7'] = df.groupby('_series_id')[price_col].shift(7)

    # --- Rolling features (shift before roll - leakage free) ---
    for window in [7, 28]:
        # Rolling mean of sales
        df[f'rolling_mean_{window}'] = (
            df.groupby('_series_id')['sales']
            .shift(1)  # Shift first!
            .rolling(window=window, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )
        # Rolling std of sales
        df[f'rolling_std_{window}'] = (
            df.groupby('_series_id')['sales']
            .shift(1)
            .rolling(window=window, min_periods=2)
            .std()
            .reset_index(level=0, drop=True)
        )

    # Rolling mean of price
    if price_col in df.columns:
        df['mean_price_rolling_mean_4'] = (
            df.groupby('_series_id')[price_col]
            .shift(1)
            .rolling(window=4, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )

    # --- Sales growth ---
    df['sales_growth'] = (df['sales_lag_1'] - df['sales_lag_7']) / df['sales_lag_7'].replace(0, np.nan)
    df['sales_growth'] = df['sales_growth'].fillna(0)

    # --- Zero frequency (using shifted sales) ---
    df['zero_freq'] = (
        df.groupby('_series_id')['sales']
        .shift(1)
        .rolling(window=28, min_periods=1)
        .apply(lambda x: float(np.mean(x == 0)))
        .reset_index(level=0, drop=True)
    )

    # --- Calendar features ---
    # Ensure date is datetime
    df['date'] = pd.to_datetime(df['date'])
    df['wday'] = df['date'].dt.weekday + 1  # 1-7 (Monday=1)
    df['month'] = df['date'].dt.month
    df['year'] = df['date'].dt.year
    df['quarter'] = df['date'].dt.quarter
    df['is_weekend'] = df['wday'].isin([6, 7]).astype(int)
    df['is_month_start'] = df['date'].dt.is_month_start.astype(int)
    df['is_month_end'] = df['date'].dt.is_month_end.astype(int)

    # Event features
    event_cols = ['event_type_1', 'event_type_2']
    for col in event_cols:
        if col not in df.columns:
            df[col] = 'None'
    df['has_event'] = df[event_cols].notna().any(axis=1).astype(int)
    df['event_type_1'] = df['event_type_1'].fillna('None').astype(str)
    df['event_type_2'] = df['event_type_2'].fillna('None').astype(str)

    # SNAP - for aggregated levels, we can use average or store-specific
    # For L1/L2/store-wide: use store-level SNAP
    # For national: use average across states
    if 'store_id' in df.columns:
        df['snap'] = df.apply(lambda row: snap_for_store(row, row['store_id']), axis=1)
    else:
        # National level: average SNAP
        df['snap'] = 0  # Will be enriched later if needed

    # Drop helper column
    df = df.drop(columns=['_series_id'])

    # Fill NaN in numeric features with 0
    for col in AGG_NUMERIC_FEATURES:
        if col in df.columns:
            df[col] = df[col].fillna(0)

    # Fill NaN in categorical features with 'None'
    for col in AGG_CATEGORICAL_FEATURES:
        if col in df.columns:
            df[col] = df[col].fillna('None')

    return df


def prepare_aggregated_training_data(
    df: pd.DataFrame,
    id_cols: List[str],
    start_d: int,
    end_d: int,
    feature_cols: List[str] = None,
    target_col: str = 'sales'
) -> pd.DataFrame:
    """
    Prepare training data for aggregated models.

    Parameters
    ----------
    df : pd.DataFrame
        Aggregated history with features already built.
    id_cols : list of str
        Identifier columns.
    start_d, end_d : int
        Training date range (inclusive).
    feature_cols : list of str, optional
        Feature columns to use (defaults to AGG_FEATURE_COLS).
    target_col : str
        Target column name.

    Returns
    -------
    pd.DataFrame
        Training data with features and target.
    """
    if feature_cols is None:
        feature_cols = [c for c in AGG_FEATURE_COLS if c in df.columns]
    else:
        # Preserve explicitly supplied feature list, but drop any not present in df
        feature_cols = [c for c in feature_cols if c in df.columns]

    # Filter date range
    mask = (df['d_num'] >= start_d) & (df['d_num'] <= end_d)
    train_df = df.loc[mask, id_cols + ['d_num', 'date', target_col] + feature_cols].copy()

    # Ensure categorical dtype
    for col in AGG_CATEGORICAL_FEATURES:
        if col in train_df.columns:
            train_df[col] = train_df[col].astype('category')

    return train_df


def load_aggregated_calendar_features(start_d: int, end_d: int) -> pd.DataFrame:
    """Load calendar features for future dates for aggregated forecasting."""
    cal = load_calendar_full()
    future = cal[(cal['d_num'] >= start_d) & (cal['d_num'] <= end_d)].copy()
    return future


# ----------------------------------------------------------------------------
# Backtesting data loading for specific windows
# ----------------------------------------------------------------------------
def load_backtest_data(
    con,
    window: Dict,
    id_batch: Optional[List[str]] = None
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load training and test data for a specific backtest window.

    Parameters
    ----------
    con : duckdb connection
        DuckDB connection.
    window : dict
        Backtest window config (from prepare_backtest_windows or prepare_multi_horizon_backtest_windows).
    id_batch : list of str, optional
        Specific item-stores to load (for memory efficiency).

    Returns
    -------
    tuple of (train_df, test_df)
        Training and test DataFrames with features and target.
    """
    train_start = window['train_start']
    train_end = window['train_end']
    test_start = window['test_start']
    test_end = window['test_end']

    where_train = f"d_num BETWEEN {train_start} AND {train_end}"
    where_test = f"d_num BETWEEN {test_start} AND {test_end}"

    if id_batch is not None:
        id_list = ",".join(f"'{i}'" for i in id_batch)
        where_train += f" AND id IN ({id_list})"
        where_test += f" AND id IN ({id_list})"

    select_cols = ", ".join(ID_COLS + FEATURE_COLS + [TARGET_COL, 'd_num', 'date'])

    train_sql = f"""
    SELECT {select_cols}
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE {where_train}
    ORDER BY d_num, id
    """

    test_sql = f"""
    SELECT {select_cols}
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE {where_test}
    ORDER BY d_num, id
    """

    train_df = con.execute(train_sql).fetchdf()
    test_df = con.execute(test_sql).fetchdf()

    return train_df, test_df


def load_aggregated_backtest_data(
    df: pd.DataFrame,
    window: Dict,
    id_cols: List[str]
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load training and test data for aggregated series backtesting.

    Parameters
    ----------
    df : pd.DataFrame
        Aggregated history with features built.
    window : dict
        Backtest window config.
    id_cols : list of str
        Identifier columns for the aggregated level.

    Returns
    -------
    tuple of (train_df, test_df)
        Training and test DataFrames.
    """
    train_start = window['train_start']
    train_end = window['train_end']
    test_start = window['test_start']
    test_end = window['test_end']

    train_mask = (df['d_num'] >= train_start) & (df['d_num'] <= train_end)
    test_mask = (df['d_num'] >= test_start) & (df['d_num'] <= test_end)

    train_df = df.loc[train_mask].copy()
    test_df = df.loc[test_mask].copy()

    return train_df, test_df
