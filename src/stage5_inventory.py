"""
Stage 5: Inventory Optimisation (Production Engine)
AI-Powered Inventory & Demand Intelligence System

Computes per-item-store safety stock, reorder points, and inventory plans
for the 28-day forecast horizon (d_1914–d_1941) using Stage 4 forecasts
as demand input.

Approved inventory assumptions (configurable via PolicyConfig):
- Lead time: 7 days
- Review period: 7 days
- Regular service level: 95% (z ≈ 1.645)
- Critical service level: 97.5% (z ≈ 1.96)
- Critical IDs: configurable set, default empty
- Supplier availability: 95% (simulated, deterministic per ID)
- Current inventory: simulated, varying by item-store
- Ordering cost: $50 per order (assumed)
- Holding cost rate: 20% annually (assumed)
- Unit cost: $1.00 (assumed)

Key design decisions (memory-conscious, 8 GB RAM):
- DuckDB streaming Parquet reads — no full 58M-row dataset loaded into Pandas.
- Item-stores processed in batches (BATCH_SIZE=5000) to cap memory.
- Stage 4 forecasts are read-only input; model is NOT retrained.
- Safety stock: z × σ_daily × √lead_time × horizon_factor.
- Horizon-aware: buffer grows from 1.0× at day 1 → 1.182× at day 28
  (matching measured 18.2% recursive degradation week 1→4).
  Configurable via HORIZON_DEGRADATION_FACTOR.
- Segment-differentiated: intermittent (>50% zeros) gets REGULAR service level (95%).
  Only explicitly configured CRITICAL IDs get 97.5% service level.
  Intermittent demand pattern alone does NOT elevate service level.
- Reorder point = mean_daily_demand × lead_time + safety_stock.
- Target level (for replenishment) = mean_daily_demand × (lead_time + review_period) + safety_stock.
- Supplier availability simulated; unavailable → deferred quantity.
- Data quality flags: invalid_data, data_quality_flag, actionable_replenishment.
- All assumptions labeled in output (simulated_data=True, assumed_* columns).

Outputs (v2 paths, prototypes preserved):
- stage5_inventory_plan_v2.parquet
- stage5_inventory_plan_v2.csv
- stage5_segment_summary_v2.csv
"""

import gc
import hashlib
import json
import logging
import math
import random
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Set

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import norm

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "processed"
FORECAST_DIR = DATA_DIR / "forecasting"
SOURCE_PARQUET = DATA_DIR / "sales_features_rebuilt.parquet"
FORECASTS_PARQUET = FORECAST_DIR / "stage4_forecasts_lightgbm.parquet"
FORECASTS_CSV = FORECAST_DIR / "stage4_forecasts_lightgbm.csv"
CALENDAR_PATH = ROOT / "data" / "raw" / "calendar.csv"
PRICES_PATH = ROOT / "data" / "raw" / "sell_prices.csv"
PLAN_PARQUET = FORECAST_DIR / "stage5_inventory_plan_v2.parquet"
PLAN_CSV = FORECAST_DIR / "stage5_inventory_plan_v2.csv"
SEGMENT_SUMMARY_CSV = FORECAST_DIR / "stage5_segment_summary_v2.csv"

FORECAST_DIR.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# Date configuration
# ----------------------------------------------------------------------------
LAST_D_NUM = 1913          # Last observed sales day (2016-04-24)
FORECAST_START_D = 1914    # d_1914 -> 2016-04-25
FORECAST_END_D = 1941      # d_1941 -> 2016-05-22
FORECAST_HORIZON = 28

# Recent history window for demand statistics (matches Stage 4 final training)
HISTORY_START_D = 1700
HISTORY_END_D = 1913

# ----------------------------------------------------------------------------
# Policy Configuration
# ----------------------------------------------------------------------------
@dataclass
class PolicyConfig:
    """
    Inventory policy configuration.
    All assumed/estimated values are explicitly labeled in output.
    """
    # Critical item IDs (business-critical, explicitly configured)
    critical_ids: Set[str] = field(default_factory=set)

    # Supplier availability probability (simulated, deterministic per ID)
    supplier_availability: float = 0.95

    # Lead time and review period (days) — ASSUMED
    lead_time_days: int = 7
    review_period_days: int = 7

    # Service levels
    service_level_regular: float = 0.95      # 95% for regular items
    service_level_critical: float = 0.975    # 97.5% for critical items

    # Intermittent demand threshold (demand pattern only, NOT business criticality)
    intermittent_zero_rate_threshold: float = 0.5

    # Horizon degradation factor (configurable, measured 18.2% week 1→4)
    horizon_degradation_factor: float = 1.182

    # Cost assumptions (ASSUMED — labeled in output)
    ordering_cost: float = 50.0
    holding_cost_rate: float = 0.20
    unit_cost: float = 1.0

    # Reproducibility seed
    seed: int = 42

    # History window
    history_start_d: int = HISTORY_START_D
    history_end_d: int = HISTORY_END_D
    horizon_days: int = FORECAST_HORIZON

    def z_regular(self) -> float:
        """Z-score for regular service level."""
        return float(norm.ppf(self.service_level_regular))

    def z_critical(self) -> float:
        """Z-score for critical service level."""
        return float(norm.ppf(self.service_level_critical))

# Default policy instance
DEFAULT_POLICY = PolicyConfig()

# ----------------------------------------------------------------------------
# Memory configuration (8 GB RAM)
# ----------------------------------------------------------------------------
BATCH_SIZE = 5000      # Item-stores per batch

log = logging.getLogger("stage5_inventory")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


# ----------------------------------------------------------------------------
# Simulated Providers (deterministic, SHA-256 based)
# ----------------------------------------------------------------------------
class SimulatedInventory:
    """SIMULATED current inventory state — not real business data."""
    def __init__(self, on_hand_units: float, in_transit_units: float = 0.0):
        self.on_hand_units = on_hand_units
        self.in_transit_units = in_transit_units


class SimulatedInventoryProvider:
    """Deterministic simulated on-hand stock per item-store (seeded with SHA-256)."""
    def __init__(self, seed: int = 42):
        self.base_seed = seed

    def _stable_seed(self, id_: str) -> int:
        """Generate stable seed from ID using SHA-256, combined with base seed."""
        combined = f"{self.base_seed}:{id_}"
        hash_bytes = hashlib.sha256(combined.encode()).digest()
        return int.from_bytes(hash_bytes[:8], byteorder='big') & 0xFFFFFFFF

    def stock_for(self, id_: str, mean_daily: float, std_daily: float) -> SimulatedInventory:
        """Simulate on-hand and in-transit inventory for an item-store."""
        seed = self._stable_seed(id_)
        rng = random.Random(seed)
        factor = rng.uniform(0.5, 2.5)
        lt_demand = mean_daily * 7.0
        on_hand = max(0.0, lt_demand * factor + rng.gauss(0, std_daily))
        in_transit = rng.choice([0.0, lt_demand * 0.5]) if rng.random() < 0.3 else 0.0
        return SimulatedInventory(on_hand_units=round(on_hand, 2), in_transit_units=round(in_transit, 2))


class SimulatedSupplierProvider:
    """Simulated supplier availability (deterministic per ID using SHA-256)."""
    def __init__(self, availability_prob: float = 0.95, seed: int = 42):
        self.availability_prob = availability_prob
        self.base_seed = seed

    def _stable_seed(self, id_: str) -> int:
        """Generate stable seed from ID using SHA-256."""
        combined = f"{self.base_seed}:supplier:{id_}"
        hash_bytes = hashlib.sha256(combined.encode()).digest()
        return int.from_bytes(hash_bytes[:8], byteorder='big') & 0xFFFFFFFF

    def available(self, id_: str) -> bool:
        """Deterministic supplier availability per item-store."""
        seed = self._stable_seed(id_)
        rng = random.Random(seed)
        return rng.random() < self.availability_prob


# ----------------------------------------------------------------------------
# Utility Functions
# ----------------------------------------------------------------------------
def get_con() -> duckdb.DuckDBPyConnection:
    """Create a DuckDB connection configured for 8 GB RAM."""
    con = duckdb.connect()
    con.execute("PRAGMA memory_limit='4GB'")
    con.execute("PRAGMA threads=4")
    return con


def _verify_forecast_integrity(forecast_path: Path) -> Dict:
    """Verify Stage 4 forecast artifact integrity (mtime and SHA-256 hash)."""
    if not forecast_path.exists():
        return {"ok": False, "error": "Forecast file not found", "path": str(forecast_path)}

    stat = forecast_path.stat()
    mtime = stat.st_mtime
    size = stat.st_size

    hash_sha256 = hashlib.sha256()
    with open(forecast_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_sha256.update(chunk)
    file_hash = hash_sha256.hexdigest()

    return {
        "ok": True,
        "path": str(forecast_path),
        "mtime": mtime,
        "size": size,
        "sha256": file_hash,
    }


def _check_stage5_artifact_protection() -> Dict:
    """Verify existing Stage 5 prototype artifacts are not overwritten."""
    prototype_paths = {
        "stage5_plan_parquet": FORECAST_DIR / "stage5_inventory_plan.parquet",
        "stage5_plan_csv": FORECAST_DIR / "stage5_inventory_plan.csv",
        "stage5_segment_summary": FORECAST_DIR / "stage5_segment_summary.csv",
    }
    results = {}
    for name, path in prototype_paths.items():
        if path.exists():
            stat = path.stat()
            results[name] = {
                "exists": True,
                "path": str(path),
                "mtime": stat.st_mtime,
                "size": stat.st_size,
            }
        else:
            results[name] = {"exists": False, "path": str(path)}
    return results


# ----------------------------------------------------------------------------
# Data Loading (Batched, DuckDB Streaming)
# ----------------------------------------------------------------------------
def load_demand_stats(
    con: duckdb.DuckDBPyConnection,
    id_batch: List[str],
    cfg: PolicyConfig,
) -> pd.DataFrame:
    """
    Compute per-item-store demand statistics from recent history using DuckDB.
    Uses parameterized queries to prevent SQL injection.
    """
    placeholders = ",".join(["?" for _ in id_batch])
    sql = f"""
    SELECT id,
           AVG(sales) AS mean_daily_sales,
           STDDEV(sales) AS std_daily_sales,
           AVG(CASE WHEN sales = 0 THEN 1 ELSE 0 END) AS zero_rate,
           COUNT(*) AS n_days,
           SUM(CASE WHEN sales = 0 THEN 1 ELSE 0 END) AS n_zero_days
    FROM read_parquet(?)
    WHERE d_num BETWEEN ? AND ?
      AND id IN ({placeholders})
    GROUP BY id
    """
    params = [str(SOURCE_PARQUET), cfg.history_start_d, cfg.history_end_d] + id_batch
    df = con.execute(sql, params).fetchdf()

    # Handle missing stats — don't silently convert to zero demand
    df["std_daily_sales"] = df["std_daily_sales"].fillna(0.0)
    df["mean_daily_sales"] = df["mean_daily_sales"].fillna(0.0)
    df["zero_rate"] = df["zero_rate"].fillna(1.0)  # No history -> assume intermittent
    df["n_days"] = df["n_days"].fillna(0).astype(int)
    df["n_zero_days"] = df["n_zero_days"].fillna(0).astype(int)

    # Ensure all requested IDs are present
    base_df = pd.DataFrame({"id": id_batch})
    df = base_df.merge(df, on="id", how="left")

    # Fill NaN for IDs with no historical data at all
    df["std_daily_sales"] = df["std_daily_sales"].fillna(0.0)
    df["mean_daily_sales"] = df["mean_daily_sales"].fillna(0.0)
    df["zero_rate"] = df["zero_rate"].fillna(1.0)
    df["n_days"] = df["n_days"].fillna(0).astype(int)
    df["n_zero_days"] = df["n_zero_days"].fillna(0).astype(int)

    return df


def load_forecasts(
    con: duckdb.DuckDBPyConnection,
    id_batch: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    Load Stage 4 forecasts for the full horizon (or a batch of IDs).
    Returns DataFrame: id, d_num, date, sales_pred, model
    """
    if id_batch is None:
        sql = "SELECT id, d_num, date, sales_pred, model FROM read_parquet(?) WHERE d_num BETWEEN ? AND ? ORDER BY id, d_num"
        params = [str(FORECASTS_PARQUET), FORECAST_START_D, FORECAST_END_D]
    else:
        placeholders = ",".join(["?" for _ in id_batch])
        sql = f"SELECT id, d_num, date, sales_pred, model FROM read_parquet(?) WHERE d_num BETWEEN ? AND ? AND id IN ({placeholders}) ORDER BY id, d_num"
        params = [str(FORECASTS_PARQUET), FORECAST_START_D, FORECAST_END_D] + id_batch

    df = con.execute(sql, params).fetchdf()
    df["sales_pred"] = df["sales_pred"].fillna(0.0).clip(lower=0.0)
    return df


# ----------------------------------------------------------------------------
# Core Computation
# ----------------------------------------------------------------------------
def compute_engineering(
    id_batch: List[str],
    cfg: PolicyConfig,
    con: duckdb.DuckDBPyConnection,
    forecast_integrity: Dict,
    stage5_protection: Dict,
) -> pd.DataFrame:
    """
    Compute inventory plan for a batch of item-stores.
    Returns per-item-store (not per-day) engineering metrics.
    """
    stats = load_demand_stats(con, id_batch, cfg)
    fc = load_forecasts(con, id_batch)

    # Horizon expected demand per id
    horizon = fc.groupby("id", as_index=False).agg(
        expected_demand_horizon=("sales_pred", "sum"),
        mean_forecast_daily=("sales_pred", "mean"),
    )

    # Ensure all requested IDs are in output
    base_df = pd.DataFrame({"id": id_batch})
    df = base_df.merge(stats, on="id", how="left")
    df = df.merge(horizon, on="id", how="left")
    df["expected_demand_horizon"] = df["expected_demand_horizon"].fillna(0.0)
    df["mean_forecast_daily"] = df["mean_forecast_daily"].fillna(0.0)

    # --- A. Separate demand intermittency and business criticality ---
    # is_intermittent: demand pattern (zero rate) — does NOT elevate service level
    df["is_intermittent"] = df["zero_rate"] > cfg.intermittent_zero_rate_threshold
    # is_critical: business criticality (explicitly configured IDs only)
    df["is_critical"] = df["id"].isin(cfg.critical_ids) if cfg.critical_ids else False

    # Demand segment labels
    df["demand_segment"] = np.where(df["is_intermittent"], "intermittent", "regular")
    df["is_critical"] = df["is_critical"].astype(bool)

    # Service level assignment: critical gets 97.5%, regular gets 95%
    # (intermittent pattern alone does NOT elevate service level)
    df["z_score"] = np.where(df["is_critical"], cfg.z_critical(), cfg.z_regular())
    df["service_level"] = np.where(df["is_critical"], cfg.service_level_critical, cfg.service_level_regular)

    # --- B. Data quality flags ---
    df["invalid_data"] = (
        (df["n_days"] < 30) |                    # insufficient history
        (df["mean_daily_sales"] < 0) |           # impossible negative mean
        (df["std_daily_sales"] < 0) |            # impossible negative std
        (df["mean_forecast_daily"] < 0) |        # impossible negative forecast
        (df["expected_demand_horizon"] < 0) |    # impossible negative total
        (df["n_days"] == 0)                      # no historical data at all
    )

    def quality_flag(row):
        flags = []
        if row["n_days"] == 0:
            flags.append("no_history")
        elif row["n_days"] < 30:
            flags.append("low_history")
        if row["mean_daily_sales"] < 0:
            flags.append("negative_mean")
        if row["std_daily_sales"] < 0:
            flags.append("negative_std")
        if row["mean_forecast_daily"] < 0:
            flags.append("negative_forecast")
        if row["expected_demand_horizon"] < 0:
            flags.append("negative_horizon")
        if row["zero_rate"] >= 0.99:
            flags.append("near_zero_demand")
        return "|".join(flags) if flags else "ok"

    df["data_quality_flag"] = df.apply(quality_flag, axis=1)

    # --- C. Safety stock: z * sigma * sqrt(lead_time) * horizon_factor (day 1 base) ---
    # std floor at 0
    df["std_adj"] = df["std_daily_sales"].clip(lower=0.0)

    # Base safety stock (day 1 horizon factor = 1.0)
    df["safety_stock_day1"] = df["z_score"] * df["std_adj"] * math.sqrt(cfg.lead_time_days)
    df["safety_stock_day1"] = df["safety_stock_day1"].clip(lower=0.0)

    # --- D. Reorder point (policy target) ---
    df["reorder_point"] = df["mean_daily_sales"] * cfg.lead_time_days + df["safety_stock_day1"]

    # --- E. Simulated inventory & supplier ---
    inv_prov = SimulatedInventoryProvider(seed=cfg.seed)
    sup_prov = SimulatedSupplierProvider(availability_prob=cfg.supplier_availability, seed=cfg.seed)

    on_hand_list, in_transit_list, avail_list = [], [], []
    for _, r in df.iterrows():
        inv = inv_prov.stock_for(r["id"], float(r["mean_daily_sales"]), float(r["std_adj"]))
        on_hand_list.append(inv.on_hand_units)
        in_transit_list.append(inv.in_transit_units)
        avail_list.append(sup_prov.available(r["id"]))
    df["sim_on_hand_units"] = on_hand_list
    df["sim_in_transit_units"] = in_transit_list
    df["sim_supplier_available"] = avail_list

    # --- F. Replenishment with review period & supplier availability ---
    # Target level covers lead_time + review_period
    horizon_cover = cfg.lead_time_days + cfg.review_period_days
    df["target_level"] = df["mean_daily_sales"] * horizon_cover + df["safety_stock_day1"]
    df["recommended_order_qty"] = (df["target_level"] - df["sim_on_hand_units"] - df["sim_in_transit_units"]).clip(lower=0.0)
    df["recommended_order_qty"] = df["recommended_order_qty"].round(2)

    # Supplier unavailable → deferred quantity
    df["supplier_unavailable"] = ~df["sim_supplier_available"]
    df["deferred_quantity"] = np.where(
        df["supplier_unavailable"],
        df["recommended_order_qty"],
        0.0
    )
    df["recommended_order_qty_fulfilled"] = np.where(
        df["supplier_unavailable"],
        0.0,
        df["recommended_order_qty"]
    )

    # --- G. EOQ as reference-only, clearly labeled ---
    df["annual_demand"] = df["mean_daily_sales"] * 365.0
    denom = cfg.holding_cost_rate * cfg.unit_cost
    df["eoq_reference"] = np.where(
        (denom > 0) & (df["annual_demand"] > 0),
        np.sqrt(2.0 * df["annual_demand"] * cfg.ordering_cost / denom),
        0.0,
    )
    df["eoq_reference"] = df["eoq_reference"].round(2)
    df["eoq_is_estimated_reference"] = True
    df["eoq_assumed_ordering_cost"] = cfg.ordering_cost
    df["eoq_assumed_holding_cost_rate"] = cfg.holding_cost_rate
    df["eoq_assumed_unit_cost"] = cfg.unit_cost

    # --- H. Flag columns ---
    df["flag_intermittent"] = df["is_intermittent"]
    df["flag_zero_demand_history"] = df["zero_rate"] >= 0.99
    df["flag_low_history"] = df["n_days"] < 30
    df["flag_critical"] = df["is_critical"]

    # --- I. Labeling columns (all assumptions explicit) ---
    df["simulated_data"] = True
    df["assumed_lead_time_days"] = cfg.lead_time_days
    df["assumed_review_period_days"] = cfg.review_period_days
    df["assumed_service_level_regular"] = cfg.service_level_regular
    df["assumed_service_level_critical"] = cfg.service_level_critical
    df["assumed_supplier_availability"] = cfg.supplier_availability
    df["assumed_ordering_cost"] = cfg.ordering_cost
    df["assumed_holding_cost_rate"] = cfg.holding_cost_rate
    df["assumed_unit_cost"] = cfg.unit_cost
    df["assumed_horizon_degradation_factor"] = cfg.horizon_degradation_factor
    df["assumed_intermittent_threshold"] = cfg.intermittent_zero_rate_threshold

    # --- J. Integrity metadata ---
    df["forecast_integrity_mtime"] = forecast_integrity.get("mtime")
    df["forecast_integrity_sha256"] = forecast_integrity.get("sha256")
    df["stage5_prototype_protected"] = any(v.get("exists", False) for v in stage5_protection.values())

    # --- K. Actionable flag ---
    df["actionable_replenishment"] = ~df["invalid_data"]

    return df


def expand_to_horizon(
    engineering: pd.DataFrame,
    forecasts: pd.DataFrame,
    cfg: PolicyConfig,
) -> pd.DataFrame:
    """
    Expand per-item-store engineering metrics to per-day horizon plan.
    """
    # Merge forecasts (per-day) with engineering (per-id)
    plan = forecasts.merge(engineering, on="id", how="left")

    # Day offset within horizon (1-indexed)
    plan["day_offset"] = plan["d_num"] - FORECAST_START_D + 1

    # Horizon factor: linear ramp from 1.0 (day 1) to degradation_factor (day 28)
    plan["horizon_factor"] = 1.0 + (
        (cfg.horizon_degradation_factor - 1.0) * (plan["day_offset"] - 1) / (cfg.horizon_days - 1)
    )

    # Safety stock per day = day1_base * horizon_factor
    plan["safety_stock"] = plan["safety_stock_day1"] * plan["horizon_factor"]
    plan["safety_stock"] = plan["safety_stock"].clip(lower=0.0)

    # Reorder point (constant across horizon for a given id)
    # Recomputed here for clarity: mean_daily * lead_time + safety_stock(day)
    plan["reorder_point"] = plan["mean_daily_sales"] * cfg.lead_time_days + plan["safety_stock"]

    # Coverage days
    plan["coverage_days"] = np.where(
        plan["mean_daily_sales"] > 0,
        plan["reorder_point"] / plan["mean_daily_sales"],
        np.inf,
    )

    # Expected units for this specific day
    plan["expected_units_day"] = plan["sales_pred"]

    # Select and order output columns
    output_cols = [
        'id', 'd_num', 'date', 'sales_pred', 'model',
        'mean_daily_sales', 'std_daily_sales', 'zero_rate', 'n_days',
        'demand_segment', 'is_intermittent', 'is_critical',
        'z_score', 'service_level',
        'day_offset', 'horizon_factor',
        'assumed_lead_time_days', 'assumed_review_period_days',
        'assumed_service_level_regular', 'assumed_service_level_critical',
        'assumed_supplier_availability', 'assumed_horizon_degradation_factor',
        'assumed_intermittent_threshold',
        'safety_stock_day1', 'safety_stock', 'reorder_point', 'coverage_days',
        'expected_units_day', 'expected_demand_horizon',
        'sim_on_hand_units', 'sim_in_transit_units',
        'sim_supplier_available', 'supplier_unavailable',
        'deferred_quantity', 'recommended_order_qty', 'recommended_order_qty_fulfilled',
        'target_level', 'eoq_reference',
        'eoq_is_estimated_reference', 'eoq_assumed_ordering_cost',
        'eoq_assumed_holding_cost_rate', 'eoq_assumed_unit_cost',
        'flag_intermittent', 'flag_zero_demand_history', 'flag_low_history', 'flag_critical',
        'invalid_data', 'data_quality_flag', 'actionable_replenishment',
        'simulated_data',
        'forecast_integrity_mtime', 'forecast_integrity_sha256',
        'stage5_prototype_protected',
    ]
    plan = plan[output_cols].sort_values(['id', 'd_num']).reset_index(drop=True)
    return plan


def compute_segment_summary(plan: pd.DataFrame) -> pd.DataFrame:
    """Compute segment-level summary statistics from the inventory plan."""
    summary_rows = []
    for segment in ['regular', 'intermittent']:
        seg = plan[plan['demand_segment'] == segment]
        if seg.empty:
            continue
        summary_rows.append({
            'demand_segment': segment,
            'n_item_stores': seg['id'].nunique(),
            'mean_daily_sales': seg['mean_daily_sales'].mean(),
            'mean_std_daily_sales': seg['std_daily_sales'].mean(),
            'mean_zero_rate': seg['zero_rate'].mean(),
            'mean_safety_stock_day1': seg[seg['day_offset'] == 1]['safety_stock'].mean(),
            'mean_safety_stock_day28': seg[seg['day_offset'] == 28]['safety_stock'].mean(),
            'mean_reorder_point': seg['reorder_point'].mean(),
            'total_safety_stock_day1': seg[seg['day_offset'] == 1]['safety_stock'].sum(),
            'total_safety_stock_day28': seg[seg['day_offset'] == 28]['safety_stock'].sum(),
            'total_expected_units_horizon': seg['sales_pred'].sum(),
            'n_critical': seg[seg['is_critical']]['id'].nunique(),
            'n_actionable': seg[seg['actionable_replenishment']]['id'].nunique(),
            'n_invalid_data': seg[seg['invalid_data']]['id'].nunique(),
        })
    summary = pd.DataFrame(summary_rows)
    return summary


# ----------------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------------
def validate_plan(plan: pd.DataFrame, expected_ids: int = 30490, expected_days: int = 28) -> Dict:
    """Automated validation checks on the production plan."""
    checks = {}
    checks["rows"] = len(plan)
    checks["unique_ids"] = int(plan["id"].nunique()) if "id" in plan.columns else -1
    checks["unique_days"] = int(plan["d_num"].nunique()) if "d_num" in plan.columns else -1
    checks["null_id"] = int(plan["id"].isna().sum()) if "id" in plan.columns else -1
    checks["neg_safety_stock"] = int((plan["safety_stock"] < 0).sum()) if "safety_stock" in plan.columns else -1
    checks["neg_reorder_point"] = int((plan["reorder_point"] < 0).sum()) if "reorder_point" in plan.columns else -1
    checks["neg_order_qty"] = int((plan["recommended_order_qty"] < 0).sum()) if "recommended_order_qty" in plan.columns else -1
    checks["all_simulated_true"] = bool(plan["simulated_data"].all()) if "simulated_data" in plan.columns else False
    checks["has_data_quality_flag"] = "data_quality_flag" in plan.columns
    checks["has_invalid_data"] = "invalid_data" in plan.columns
    checks["has_supplier_unavailable"] = "supplier_unavailable" in plan.columns
    checks["has_deferred_quantity"] = "deferred_quantity" in plan.columns
    checks["has_eoq_reference"] = "eoq_reference" in plan.columns
    checks["forecast_integrity_recorded"] = "forecast_integrity_sha256" in plan.columns
    checks["horizon_factor_range"] = (
        float(plan["horizon_factor"].min()),
        float(plan["horizon_factor"].max())
    ) if "horizon_factor" in plan.columns else (-1, -1)

    # Expected values (from prototype run)
    checks["expected_rows"] = expected_ids * expected_days
    checks["expected_unique_ids"] = expected_ids
    checks["expected_unique_days"] = expected_days

    # Pass/fail
    checks["PASS_row_count"] = checks["rows"] == checks["expected_rows"]
    checks["PASS_unique_ids"] = checks["unique_ids"] == checks["expected_unique_ids"]
    checks["PASS_unique_days"] = checks["unique_days"] == checks["expected_unique_days"]
    checks["PASS_no_null_ids"] = checks["null_id"] == 0
    checks["PASS_no_neg_safety_stock"] = checks["neg_safety_stock"] == 0
    checks["PASS_no_neg_reorder_point"] = checks["neg_reorder_point"] == 0
    checks["PASS_no_neg_order_qty"] = checks["neg_order_qty"] == 0
    checks["PASS_all_simulated"] = checks["all_simulated_true"]
    checks["PASS_horizon_factor"] = abs(checks["horizon_factor_range"][0] - 1.0) < 0.01 and abs(checks["horizon_factor_range"][1] - 1.182) < 0.01

    checks["overall_pass"] = all(
        checks[k] for k in checks if k.startswith("PASS_")
    )

    return checks


def save_policy(cfg: PolicyConfig, path: Path):
    """Persist policy configuration as JSON."""
    cfg_dict = asdict(cfg)
    cfg_dict["critical_ids"] = list(cfg.critical_ids)
    path.write_text(json.dumps(cfg_dict, indent=2, default=str))


# ----------------------------------------------------------------------------
# Pipeline Execution
# ----------------------------------------------------------------------------
def run_stage5(cfg: Optional[PolicyConfig] = None):
    """Execute the full Stage 5 inventory optimisation pipeline."""
    if cfg is None:
        cfg = DEFAULT_POLICY

    con = get_con()
    try:
        # Verify forecast integrity and prototype protection
        forecast_integrity = _verify_forecast_integrity(FORECASTS_PARQUET)
        if not forecast_integrity.get("ok", False):
            raise RuntimeError(f"Forecast integrity check failed: {forecast_integrity}")
        stage5_protection = _check_stage5_artifact_protection()

        log.info("Forecast integrity: mtime=%s, sha256=%s...",
                 forecast_integrity.get("mtime"), forecast_integrity.get("sha256", "")[:16])
        for name, info in stage5_protection.items():
            if info.get("exists"):
                log.warning("PROTOTYPE ARTIFACT DETECTED (protected): %s (%d bytes)",
                            info["path"], info["size"])

        # --- Step 1: Load Stage 4 forecasts (full) ---
        log.info("Loading Stage 4 forecasts from %s", FORECASTS_PARQUET)
        forecasts = load_forecasts(con)
        log.info("Loaded %d forecast rows (%d item-stores, %d days)",
                 len(forecasts), forecasts['id'].nunique(),
                 forecasts['d_num'].nunique())

        # --- Step 2: Compute demand statistics per item-store (batched) ---
        all_ids = forecasts['id'].unique().tolist()
        log.info("Computing demand statistics for %d item-stores in batches of %d",
                 len(all_ids), BATCH_SIZE)

        all_engineering = []
        for batch_start in range(0, len(all_ids), BATCH_SIZE):
            id_batch = all_ids[batch_start:batch_start + BATCH_SIZE]
            engineering = compute_engineering(id_batch, cfg, con, forecast_integrity, stage5_protection)
            all_engineering.append(engineering)
            del engineering
            gc.collect()
            log.info("  Batch %d/%d done (%d item-stores)",
                     batch_start // BATCH_SIZE + 1,
                     (len(all_ids) + BATCH_SIZE - 1) // BATCH_SIZE,
                     len(id_batch))

        engineering = pd.concat(all_engineering, ignore_index=True)
        del all_engineering
        gc.collect()
        log.info("Computed engineering metrics for %d item-stores", len(engineering))

        # --- Step 3: Expand to per-day horizon plan ---
        log.info("Expanding to per-day horizon plan...")
        plan = expand_to_horizon(engineering, forecasts, cfg)
        del engineering, forecasts
        gc.collect()

        # --- Step 4: Validate ---
        log.info("Running automated validation checks...")
        validation = validate_plan(plan)
        for k, v in validation.items():
            if k.startswith("PASS_"):
                status = "✅" if v else "❌"
                log.info("  %s %s: %s", status, k, v)
        if not validation["overall_pass"]:
            log.error("VALIDATION FAILED — see details above")
            raise RuntimeError("Production plan validation failed")
        log.info("Validation: OVERALL PASS ✅")

        # --- Step 5: Compute segment summary ---
        log.info("Computing segment summary...")
        segment_summary = compute_segment_summary(plan)

        # --- Step 6: Save outputs (v2 paths) ---
        log.info("Saving inventory plan to %s", PLAN_PARQUET)
        plan.to_parquet(PLAN_PARQUET, index=False)
        plan.to_csv(PLAN_CSV, index=False)

        log.info("Saving segment summary to %s", SEGMENT_SUMMARY_CSV)
        segment_summary.to_csv(SEGMENT_SUMMARY_CSV, index=False)

        # Save policy config
        policy_path = FORECAST_DIR / "stage5_inventory_policy_v2.json"
        save_policy(cfg, policy_path)
        log.info("Saved policy config to %s", policy_path)

        # --- Step 7: Log key results ---
        total_units = plan['sales_pred'].sum()
        total_ss_day1 = plan[plan['day_offset'] == 1]['safety_stock'].sum()
        total_ss_day28 = plan[plan['day_offset'] == 28]['safety_stock'].sum()
        n_intermittent = plan[plan['is_intermittent']]['id'].nunique()
        n_regular = plan[~plan['is_intermittent']]['id'].nunique()
        n_critical = plan[plan['is_critical']]['id'].nunique()
        n_actionable = plan[plan['actionable_replenishment']]['id'].nunique()
        n_invalid = plan[plan['invalid_data']]['id'].nunique()
        n_supplier_unavail = plan[plan['supplier_unavailable']]['id'].nunique()
        total_deferred = plan['deferred_quantity'].sum()

        log.info("=" * 60)
        log.info("STAGE 5 INVENTORY OPTIMISATION COMPLETE (v2)")
        log.info("=" * 60)
        log.info("Item-stores: %d", plan['id'].nunique())
        log.info("Forecast days: %d (d_1914–d_1941)", FORECAST_HORIZON)
        log.info("Total plan rows: %d", len(plan))
        log.info("Regular item-stores: %d", n_regular)
        log.info("Intermittent item-stores: %d (service level 95%%, NOT elevated)", n_intermittent)
        log.info("Critical item-stores: %d (service level 97.5%%)", n_critical)
        log.info("Actionable item-stores: %d", n_actionable)
        log.info("Invalid data item-stores: %d", n_invalid)
        log.info("Supplier unavailable item-stores: %d", n_supplier_unavail)
        log.info("Total deferred quantity: %.0f units", total_deferred)
        log.info("Total expected units (28-day horizon): %.0f", total_units)
        log.info("Total safety stock (day 1): %.0f units", total_ss_day1)
        log.info("Total safety stock (day 28): %.0f units", total_ss_day28)
        log.info("Safety stock growth day1→day28: %.1f%%",
                 (total_ss_day28 / total_ss_day1 - 1) * 100 if total_ss_day1 > 0 else 0)
        log.info("Outputs:")
        log.info("  %s", PLAN_PARQUET)
        log.info("  %s", PLAN_CSV)
        log.info("  %s", SEGMENT_SUMMARY_CSV)
        log.info("  %s", policy_path)

        return plan, segment_summary, validation

    finally:
        con.close()


def run_sample(cfg: Optional[PolicyConfig] = None, n_samples: int = 10):
    """Run on a small sample of item-stores for validation (NOT full engine)."""
    if cfg is None:
        cfg = DEFAULT_POLICY

    con = get_con()
    try:
        # Get sample IDs
        ids = [r[0] for r in con.execute(
            f"SELECT DISTINCT id FROM read_parquet('{FORECASTS_PARQUET}') LIMIT {n_samples}"
        ).fetchall()]

        log.info("Running sample validation on %d item-stores: %s", len(ids), ids)

        forecast_integrity = _verify_forecast_integrity(FORECASTS_PARQUET)
        stage5_protection = _check_stage5_artifact_protection()

        engineering = compute_engineering(ids, cfg, con, forecast_integrity, stage5_protection)
        forecasts = load_forecasts(con, ids)
        plan = expand_to_horizon(engineering, forecasts, cfg)
        validation = validate_plan(plan, expected_ids=len(ids), expected_days=28)

        log.info("Sample validation: %s", "PASS" if validation["overall_pass"] else "FAIL")
        for k, v in validation.items():
            if k.startswith("PASS_"):
                log.info("  %s: %s", k, v)

        print("\n=== SAMPLE ENGINEERING OUTPUT ===")
        print(engineering[[
            "id", "mean_daily_sales", "std_daily_sales", "zero_rate",
            "is_intermittent", "is_critical", "z_score", "service_level",
            "safety_stock_day1", "reorder_point", "recommended_order_qty",
            "sim_on_hand_units", "sim_supplier_available", "supplier_unavailable",
            "deferred_quantity", "eoq_reference", "data_quality_flag", "invalid_data",
            "actionable_replenishment"
        ]].to_string(index=False))

        print("\n=== SAMPLE PLAN (first 3 days per id) ===")
        print(plan[plan['day_offset'] <= 3][[
            "id", "d_num", "sales_pred", "day_offset", "horizon_factor",
            "safety_stock", "reorder_point", "coverage_days"
        ]].to_string(index=False))

        print("\n=== VALIDATION ===")
        print(json.dumps(validation, indent=2, default=str))

        return plan, validation

    finally:
        con.close()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--sample":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        run_sample(n_samples=n)
    else:
        run_stage5()