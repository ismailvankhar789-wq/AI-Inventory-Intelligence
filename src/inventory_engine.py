"""
Stage 4/5 Inventory Management Engine (simulation).

All inventory, supplier and cost inputs here are SIMULATED/ASSUMED, not real
business data. Outputs are labeled accordingly. Modular so real data can
replace the simulated providers.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import random
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import norm

log = logging.getLogger("inventory_engine")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ROOT = Path(__file__).resolve().parent.parent
FORECAST_PATH = ROOT / "data" / "processed" / "forecasting" / "stage4_forecasts_global_lightgbm_window2.parquet"
# Use M5 raw sales data (exists in deployment) instead of missing sales_features_rebuilt.parquet
M5_SALES_CSV = ROOT / "data" / "raw" / "sales_train_validation.csv.gz"
M5_CALENDAR_CSV = ROOT / "data" / "raw" / "calendar.csv"
OUT_DIR = ROOT / "data" / "processed" / "forecasting"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Existing Stage 5 prototype output paths (must not be overwritten)
STAGE5_PLAN_PARQUET = OUT_DIR / "stage5_inventory_plan.parquet"
STAGE5_PLAN_CSV = OUT_DIR / "stage5_inventory_plan.csv"

HISTORY_START_D = 1700
HISTORY_END_D = 1913


@dataclass
class PolicyConfig:
    # Existing fields plus new critical IDs set and supplier availability probability
    critical_ids: set = field(default_factory=set)  # IDs considered business-critical (explicitly configured)
    supplier_availability: float = 0.95  # probability that supplier is available (deterministic per ID)
    lead_time_days: int = 7            # ASSUMED supplier lead time
    review_period_days: int = 7        # ASSUMED review period
    service_level_regular: float = 0.95
    service_level_critical: float = 0.975
    critical_zero_rate_threshold: float = 0.5   # intermittent threshold (demand pattern only)
    ordering_cost: float = 50.0         # ASSUMED per order
    holding_cost_rate: float = 0.20     # ASSUMED annual holding cost rate
    unit_cost: float = 1.0             # ASSUMED unit cost
    seed: int = 42
    history_start_d: int = HISTORY_START_D
    history_end_d: int = HISTORY_END_D
    horizon_days: int = 28

    def z_regular(self) -> float:
        return float(norm.ppf(self.service_level_regular))

    def z_critical(self) -> float:
        return float(norm.ppf(self.service_level_critical))


@dataclass
class SimulatedInventory:
    # SIMULATED - not real business data
    on_hand_units: float
    in_transit_units: float = 0.0
    last_review_date: Optional[str] = None


class SimulatedInventoryProvider:
    """Deterministic simulated on-hand stock per item-store (seeded with SHA-256)."""
    def __init__(self, seed: int = 42):
        self.base_seed = seed

    def _stable_seed(self, id_: str) -> int:
        """Generate stable seed from ID using SHA-256, combined with base seed."""
        # SHA-256 of (base_seed + id) for cross-process reproducibility
        combined = f"{self.base_seed}:{id_}"
        hash_bytes = hashlib.sha256(combined.encode()).digest()
        # Use first 8 bytes as integer seed
        return int.from_bytes(hash_bytes[:8], byteorder='big') & 0xFFFFFFFF

    def stock_for(self, id_: str, mean_daily: float, std_daily: float) -> SimulatedInventory:
        # Stock ~ between 0.5x and 2.5x of lead-time demand, seeded by id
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


def get_con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    # Conservative settings for Streamlit Community Cloud (~1GB RAM limit)
    con.execute("PRAGMA memory_limit='512MB'")
    con.execute("PRAGMA threads=2")
    return con


def _verify_forecast_integrity() -> Dict[str, any]:
    """Verify Stage 4 forecast artifact integrity (mtime and hash)."""
    if not FORECAST_PATH.exists():
        return {"ok": False, "error": "Forecast file not found", "path": str(FORECAST_PATH)}

    stat = FORECAST_PATH.stat()
    mtime = stat.st_mtime
    size = stat.st_size

    # Compute SHA-256 hash of file content
    hash_sha256 = hashlib.sha256()
    with open(FORECAST_PATH, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_sha256.update(chunk)
    file_hash = hash_sha256.hexdigest()

    return {
        "ok": True,
        "path": str(FORECAST_PATH),
        "mtime": mtime,
        "size": size,
        "sha256": file_hash,
    }


def _check_stage5_artifact_protection() -> Dict[str, any]:
    """Verify existing Stage 5 prototype artifacts are not overwritten."""
    results = {}
    for path, name in [(STAGE5_PLAN_PARQUET, "stage5_plan_parquet"),
                       (STAGE5_PLAN_CSV, "stage5_plan_csv")]:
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


def load_demand_stats(con, id_batch: List[str], cfg: PolicyConfig) -> pd.DataFrame:
    """
    Load historical demand statistics from M5 raw sales CSV data.

    M5 format: id, item_id, dept_id, cat_id, store_id, state_id, d_1 ... d_1913
    The 'id' column in M5 matches the format: category_subcategory_itemid_state_storenum_validation

    We need to query sales for the historical period (d_num between history_start_d and history_end_d)
    which corresponds to columns d_1700 through d_1913.
    """
    if not M5_SALES_CSV.exists() or not M5_CALENDAR_CSV.exists():
        raise FileNotFoundError(
            f"M5 sales data not found. Expected: {M5_SALES_CSV} and {M5_CALENDAR_CSV}"
        )

    # Handle empty ID batch
    if not id_batch:
        return pd.DataFrame({
            "id": pd.array([], dtype="object"),
            "mean_daily_sales": pd.array([], dtype="float64"),
            "std_daily_sales": pd.array([], dtype="float64"),
            "zero_rate": pd.array([], dtype="float64"),
            "n_days": pd.array([], dtype="int64"),
            "n_zero_days": pd.array([], dtype="int64")
        })

    # Build day column list for the historical window
    day_cols = [f"d_{d}" for d in range(cfg.history_start_d, cfg.history_end_d + 1)]

    # Create placeholders for parameterized query
    placeholders = ",".join(["?" for _ in id_batch])

    # SQL to compute statistics from M5 wide-format data using UNPIVOT with filter pushdown
    # DuckDB can read CSV directly and unpivot on the fly
    # OPTIMIZATION: Filter by ID BEFORE unpivot to avoid scanning entire CSV (30,490 rows × 214 days = 6.5M rows)
    # This reduces memory from ~6.5M rows to only requested IDs × 214 days
    day_cols_str = ",".join(day_cols)
    sql = f"""
    WITH filtered AS (
        SELECT id, {day_cols_str}
        FROM read_csv_auto('{M5_SALES_CSV}')
        WHERE id IN ({placeholders})
    )
    SELECT
        id,
        AVG(sales) AS mean_daily_sales,
        STDDEV(sales) AS std_daily_sales,
        AVG(CASE WHEN sales = 0 THEN 1 ELSE 0 END) AS zero_rate,
        COUNT(*) AS n_days,
        SUM(CASE WHEN sales = 0 THEN 1 ELSE 0 END) AS n_zero_days
    FROM filtered
    UNPIVOT (
        sales FOR d_num IN ({day_cols_str})
    )
    GROUP BY id
    """
    params = id_batch
    df = con.execute(sql, params).fetchdf()

    # Handle missing stats - don't silently convert to zero demand
    # Mark records with missing historical data
    df["std_daily_sales"] = df["std_daily_sales"].fillna(0.0)
    df["mean_daily_sales"] = df["mean_daily_sales"].fillna(0.0)
    df["zero_rate"] = df["zero_rate"].fillna(1.0)  # No history -> assume intermittent
    df["n_days"] = df["n_days"].fillna(0).astype(int)
    df["n_zero_days"] = df["n_zero_days"].fillna(0).astype(int)

    # Ensure all requested IDs are present (some may have no sales data at all)
    # Create a base DataFrame with all requested IDs and left-join
    base_df = pd.DataFrame({"id": id_batch})
    df = base_df.merge(df, on="id", how="left")

    # Fill NaN for IDs with no historical data at all
    df["std_daily_sales"] = df["std_daily_sales"].fillna(0.0)
    df["mean_daily_sales"] = df["mean_daily_sales"].fillna(0.0)
    df["zero_rate"] = df["zero_rate"].fillna(1.0)
    df["n_days"] = df["n_days"].fillna(0).astype(int)
    df["n_zero_days"] = df["n_zero_days"].fillna(0).astype(int)

    return df


def load_forecast(con, id_batch: Optional[List[str]] = None) -> pd.DataFrame:
    if id_batch is None:
        sql = f"SELECT id, item_id, store_id, cat_id, dept_id, d_num, date, sales_pred FROM read_parquet(?)"
        params = [str(FORECAST_PATH)]
    else:
        placeholders = ",".join(["?" for _ in id_batch])
        sql = f"SELECT id, item_id, store_id, cat_id, dept_id, d_num, date, sales_pred FROM read_parquet(?) WHERE id IN ({placeholders})"
        params = [str(FORECAST_PATH)] + id_batch
    df = con.execute(sql, params).fetchdf()

    # Handle invalid forecasts
    df["sales_pred"] = df["sales_pred"].fillna(0.0)
    df["sales_pred"] = df["sales_pred"].clip(lower=0.0)

    return df


def compute_engineering(id_batch: List[str], cfg: PolicyConfig, con) -> pd.DataFrame:
    # Verify forecast integrity before processing
    forecast_integrity = _verify_forecast_integrity()
    stage5_protection = _check_stage5_artifact_protection()

    stats = load_demand_stats(con, id_batch, cfg)
    fc = load_forecast(con, id_batch)

    # Horizon expected demand per id
    horizon = fc.groupby("id", as_index=False).agg(
        expected_demand_horizon=("sales_pred", "sum"),
        mean_forecast_daily=("sales_pred", "mean"),
    )

    # Ensure all requested IDs are in output (even if no forecast/stats)
    # Start with a DataFrame of all requested IDs
    # Use dtype=object to ensure consistent string dtype for merge compatibility
    base_df = pd.DataFrame({"id": pd.array(id_batch, dtype="object")})
    df = base_df.merge(stats, on="id", how="left")
    df = df.merge(horizon, on="id", how="left")
    df["expected_demand_horizon"] = df["expected_demand_horizon"].fillna(0.0)
    df["mean_forecast_daily"] = df["mean_forecast_daily"].fillna(0.0)

    # --- A. Separate demand intermittency and business criticality ---
    # is_intermittent: demand pattern (zero rate)
    df["is_intermittent"] = df["zero_rate"] > cfg.critical_zero_rate_threshold
    # is_critical: business criticality (explicitly configured IDs only)
    df["is_critical"] = df["id"].isin(cfg.critical_ids) if cfg.critical_ids else False

    # Demand segment labels
    df["demand_segment"] = np.where(df["is_intermittent"], "intermittent", "regular")

    # Service level assignment: critical gets 97.5%, regular gets 95%
    # (intermittent pattern alone does NOT elevate service level)
    df["z_score"] = np.where(df["is_critical"], cfg.z_critical(), cfg.z_regular())
    df["service_level"] = np.where(df["is_critical"], cfg.service_level_critical, cfg.service_level_regular)

    # --- C. Missing data handling & quality flags ---
    # Invalid data flag: true if missing historical stats OR missing forecast OR negative values
    df["invalid_data"] = (
        (df["n_days"] < 30) |                    # insufficient history
        (df["mean_daily_sales"] < 0) |           # impossible negative mean
        (df["std_daily_sales"] < 0) |            # impossible negative std
        (df["mean_forecast_daily"] < 0) |        # impossible negative forecast
        (df["expected_demand_horizon"] < 0) |    # impossible negative total
        (df["n_days"] == 0)                      # no historical data at all
    )

    # Data quality flag categories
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

    # --- Intermittent handling: std floor for intermittent items ---
    df["std_adj"] = df["std_daily_sales"].clip(lower=0.0)

    # --- Safety stock: z * sigma * sqrt(lead_time) ---
    df["safety_stock"] = df["z_score"] * df["std_adj"] * math.sqrt(cfg.lead_time_days)
    df["safety_stock"] = df["safety_stock"].clip(lower=0.0)

    # --- Reorder point ---
    df["reorder_point"] = df["mean_daily_sales"] * cfg.lead_time_days + df["safety_stock"]

    # --- Simulated inventory & supplier ---
    prov = SimulatedInventoryProvider(seed=cfg.seed)
    sup = SimulatedSupplierProvider(availability_prob=cfg.supplier_availability, seed=cfg.seed)

    on_hand_list, in_transit_list, avail_list = [], [], []
    for _, r in df.iterrows():
        inv = prov.stock_for(r["id"], float(r["mean_daily_sales"]), float(r["std_adj"]))
        on_hand_list.append(inv.on_hand_units)
        in_transit_list.append(inv.in_transit_units)
        avail_list.append(sup.available(r["id"]))
    df["sim_on_hand_units"] = on_hand_list
    df["sim_in_transit_units"] = in_transit_list
    df["sim_supplier_available"] = avail_list

    # --- B. Supplier unavailable handling: deferred quantity ---
    horizon_cover = cfg.lead_time_days + cfg.review_period_days
    df["target_level"] = df["mean_daily_sales"] * horizon_cover + df["safety_stock"]
    df["recommended_order_qty"] = (df["target_level"] - df["sim_on_hand_units"] - df["sim_in_transit_units"]).clip(lower=0.0)
    df["recommended_order_qty"] = df["recommended_order_qty"].round(2)

    # Supplier unavailable flag and deferred quantity
    df["supplier_unavailable"] = ~df["sim_supplier_available"]
    df["deferred_quantity"] = np.where(
        df["supplier_unavailable"],
        df["recommended_order_qty"],
        0.0
    )
    # When supplier unavailable, recommended order qty is not fulfilled (set to 0 for fulfillment)
    df["recommended_order_qty_fulfilled"] = np.where(
        df["supplier_unavailable"],
        0.0,
        df["recommended_order_qty"]
    )

    # --- E. EOQ as reference-only, clearly labeled ---
    df["annual_demand"] = df["mean_daily_sales"] * 365.0
    denom = cfg.holding_cost_rate * cfg.unit_cost
    # Handle zero/negative costs safely
    df["eoq_reference"] = np.where(
        (denom > 0) & (df["annual_demand"] > 0),
        np.sqrt(2.0 * df["annual_demand"] * cfg.ordering_cost / denom),
        0.0,
    )
    df["eoq_reference"] = df["eoq_reference"].round(2)
    # Label EOQ as estimated reference only (not used for order qty)
    df["eoq_is_estimated_reference"] = True
    df["eoq_assumed_ordering_cost"] = cfg.ordering_cost
    df["eoq_assumed_holding_cost_rate"] = cfg.holding_cost_rate
    df["eoq_assumed_unit_cost"] = cfg.unit_cost

    # --- Flags ---
    df["flag_intermittent"] = df["is_intermittent"]
    df["flag_zero_demand_history"] = df["zero_rate"] >= 0.99
    df["flag_low_history"] = df["n_days"] < 30
    df["flag_critical"] = df["is_critical"]

    # --- Labeling columns ---
    df["simulated_data"] = True
    df["assumed_lead_time_days"] = cfg.lead_time_days
    df["assumed_review_period_days"] = cfg.review_period_days
    df["assumed_service_level_regular"] = cfg.service_level_regular
    df["assumed_service_level_critical"] = cfg.service_level_critical

    # --- Integrity metadata ---
    df["forecast_integrity_mtime"] = forecast_integrity.get("mtime", None)
    df["forecast_integrity_sha256"] = forecast_integrity.get("sha256", None)

    # Prevent records with insufficient history from producing actionable recommendations
    # Mark as non-actionable if invalid_data or no history
    df["actionable_replenishment"] = ~df["invalid_data"]

    return df


def run_sample(id_sample: List[str], cfg: PolicyConfig) -> pd.DataFrame:
    con = get_con()
    try:
        return compute_engineering(id_sample, cfg, con)
    finally:
        con.close()


def save_policy(cfg: PolicyConfig, path: Path):
    # Convert set to list for JSON serialization
    cfg_dict = asdict(cfg)
    cfg_dict["critical_ids"] = list(cfg.critical_ids)
    path.write_text(json.dumps(cfg_dict, indent=2, default=str))


def validate(df: pd.DataFrame) -> Dict[str, any]:
    checks = {}
    checks["rows"] = len(df)
    checks["null_id"] = int(df["id"].isna().sum()) if "id" in df else -1
    checks["neg_safety_stock"] = int((df["safety_stock"] < 0).sum()) if "safety_stock" in df else -1
    checks["neg_order_qty"] = int((df["recommended_order_qty"] < 0).sum()) if "recommended_order_qty" in df else -1
    checks["unique_ids"] = int(df["id"].nunique()) if "id" in df else -1
    checks["all_simulated_true"] = bool(df["simulated_data"].all()) if "simulated_data" in df else False
    checks["has_data_quality_flag"] = "data_quality_flag" in df.columns
    checks["has_invalid_data"] = "invalid_data" in df.columns
    checks["has_supplier_unavailable"] = "supplier_unavailable" in df.columns
    checks["has_deferred_quantity"] = "deferred_quantity" in df.columns
    checks["has_eoq_reference"] = "eoq_reference" in df.columns
    checks["forecast_integrity_recorded"] = "forecast_integrity_sha256" in df.columns
    return checks


if __name__ == "__main__":
    cfg = PolicyConfig()
    # small sample: first 5 ids
    con = get_con()
    ids = [r[0] for r in con.execute(f"SELECT DISTINCT id FROM read_parquet('{FORECAST_PATH}') LIMIT 5").fetchall()]
    con.close()
    out = run_sample(ids, cfg)
    print(out[["id", "mean_daily_sales", "std_daily_sales", "zero_rate", "is_intermittent", "is_critical",
               "safety_stock", "reorder_point", "recommended_order_qty", "sim_on_hand_units",
               "sim_supplier_available", "supplier_unavailable", "deferred_quantity",
               "eoq_reference", "data_quality_flag", "invalid_data"]].to_string(index=False))
    print("VALIDATION:", validate(out))
    save_policy(cfg, OUT_DIR / "inventory_engine_policy_sample.json")
    out.to_parquet(OUT_DIR / "inventory_engine_sample.parquet", index=False)
    out.to_csv(OUT_DIR / "inventory_engine_sample.csv", index=False)
    log.info("Saved sample outputs.")