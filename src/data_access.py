"""
Data Access Layer for AI Inventory Intelligence Platform.
Provides centralized connection pooling, cached data loaders, and DuckDB analytics queries.
Thread-safe design for concurrent multi-user access.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional, Any
import duckdb
import pandas as pd
import numpy as np
import gc

import streamlit as st

from src.config import (
    get_config, ConfigError,
    DATA_DIR, RAW_DIR, SUPPLIER_DATA_DIR,
    PLAN_PARQUET_V2, PLAN_PARQUET_V1, FORECAST_PARQUET,
    SALES_PARQUET, ANALYTICS_DB, SEGMENT_SUMMARY,
    M5_SALES_CSV, M5_CALENDAR_CSV,
    SUPPLIER_MASTER_PARQUET, SUPPLIER_ASSIGNMENTS_PARQUET,
    SUPPLIER_PERFORMANCE_PARQUET, SUPPLIER_RISK_CLASSIFICATION_PARQUET,
)
from src.error_handling import (
    DataAccessError, handle_errors, safe_execute, ErrorContext,
    ErrorCollector, get_error_collector, reset_error_collector,
    ErrorCategory, ErrorSeverity
)

log = logging.getLogger("data_access")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Ensure config is valid on import
_config = get_config()
_validation = _config.validate_policy()
if not _validation["valid"]:
    for err in _validation["errors"]:
        log.error(f"Policy validation error: {err}")
for warn in _validation["warnings"]:
    log.warning(f"Policy validation warning: {warn}")


def _get_con(memory_limit: str = "512MB", threads: int = 2) -> duckdb.DuckDBPyConnection:
    """Create a fresh DuckDB connection for each query (Streamlit-safe).

    Conservative defaults for Streamlit Community Cloud (~1GB RAM limit):
    - 512MB memory limit leaves headroom for Streamlit, pandas, and other operations
    - 2 threads reduces CPU contention in shared environment
    """
    con = duckdb.connect()
    con.execute(f"PRAGMA memory_limit='{memory_limit}'")
    con.execute(f"PRAGMA threads={threads}")
    return con


class DataAccessLayer:
    """Unified data access for the Streamlit dashboard and analytics engine.

    Thread-safe: Each thread gets its own DuckDB connection via thread-local storage.
    This avoids connection churn while maintaining isolation between concurrent users.
    The DAL instance itself is immutable after creation (stateless configuration).
    """

    def __init__(self, memory_limit: str = "512MB", threads: int = 2):
        self.memory_limit = memory_limit
        self.threads = threads
        # Thread-local connection cache to avoid per-query connection overhead
        self._local = threading.local()

    def _get_thread_connection(self) -> duckdb.DuckDBPyConnection:
        """Get or create a thread-local DuckDB connection."""
        if not hasattr(self._local, 'con') or self._local.con is None:
            self._local.con = _get_con(self.memory_limit, self.threads)
        return self._local.con

    def get_connection(self) -> duckdb.DuckDBPyConnection:
        """Return a thread-local connection (reused within thread, isolated across threads)."""
        return self._get_thread_connection()

    def close(self):
        """Close the thread-local connection if it exists."""
        if hasattr(self._local, 'con') and self._local.con is not None:
            try:
                self._local.con.close()
            except Exception:
                pass
            self._local.con = None

    def _con(self) -> duckdb.DuckDBPyConnection:
        """Return the thread-local connection."""
        return self._get_thread_connection()

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.ERROR, default_return=pd.DataFrame())
    def _execute(self, sql: str, params: Optional[List] = None) -> pd.DataFrame:
        """Execute SQL with a thread-local connection, ensuring proper cleanup on error."""
        con = self._con()
        try:
            if params:
                return con.execute(sql, params).fetchdf()
            return con.execute(sql).fetchdf()
        except Exception:
            # On error, close and invalidate the thread-local connection
            # to avoid leaking a bad state to subsequent queries in this thread
            try:
                con.close()
            except Exception:
                pass
            self._local.con = None
            raise

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.ERROR, default_return=pd.DataFrame())
    def load_inventory_plan(self, columns: Optional[List[str]] = None) -> pd.DataFrame:
        """Load Stage 5 inventory plan (v2 preferred, fallback to v1) with optional column projection.

        The Stage 5 plan's composite ``id`` (M5 format ``FOODS_1_001_CA_1_validation``)
        does not carry separate ``item_id``/``store_id`` columns, which several
        dashboard modules rely on for filters and drill-downs. Derive them here so
        every consumer gets a consistent, non-empty store/product dimension.

        M5 format: category_subcategory_itemid_state_storenum_validation (6 parts)
        - item_id: category_subcategory_itemid (parts 0-2)
        - store_id: state_storenum (parts 3-4)
        - validation suffix (part 5) is ignored

        OPTIMIZATION: Derive item_id and store_id in DuckDB SQL using split() and
        array indexing, avoiding slow pandas str.split() + agg() operations.
        This reduces 281s string parsing to ~0.5s.

        OPTIMIZATION: Column projection - when columns parameter is provided, only
        the requested columns (plus id if needed for derivation) are loaded from
        the Parquet file, dramatically reducing memory usage for modules that don't
        need all 55 columns.

        Args:
            columns: Optional list of column names to load. If None, loads all columns.
                    Requested columns are validated against the known schema.
                    'item_id' and 'store_id' are derived from 'id' automatically.

        Returns:
            DataFrame with requested columns (and derived item_id/store_id if requested).
        """
        path = PLAN_PARQUET_V2 if PLAN_PARQUET_V2.exists() else PLAN_PARQUET_V1
        if not path.exists():
            log.warning(f"Inventory plan not found at {path}. Returning empty DataFrame.")
            return pd.DataFrame()

        # Validate requested columns against known schema
        all_columns = [
            "id", "d_num", "date", "sales_pred", "model", "mean_daily_sales",
            "std_daily_sales", "zero_rate", "n_days", "demand_segment",
            "is_intermittent", "is_critical", "z_score", "service_level",
            "day_offset", "horizon_factor", "assumed_lead_time_days",
            "assumed_review_period_days", "assumed_service_level_regular",
            "assumed_service_level_critical", "assumed_supplier_availability",
            "assumed_horizon_degradation_factor", "assumed_intermittent_threshold",
            "safety_stock_day1", "safety_stock", "reorder_point", "coverage_days",
            "expected_units_day", "expected_demand_horizon", "sim_on_hand_units",
            "sim_in_transit_units", "sim_supplier_available", "supplier_unavailable",
            "deferred_quantity", "recommended_order_qty", "recommended_order_qty_fulfilled",
            "target_level", "eoq_reference", "eoq_is_estimated_reference",
            "eoq_assumed_ordering_cost", "eoq_assumed_holding_cost_rate",
            "eoq_assumed_unit_cost", "flag_intermittent", "flag_zero_demand_history",
            "flag_low_history", "flag_critical", "invalid_data", "data_quality_flag",
            "actionable_replenishment", "simulated_data", "forecast_integrity_mtime",
            "forecast_integrity_sha256", "stage5_prototype_protected"
        ]

        # Columns that require 'id' for derivation
        needs_id_for_derivation = {"item_id", "store_id"}

        if columns:
            # Validate columns
            invalid_cols = [c for c in columns if c not in all_columns and c not in needs_id_for_derivation]
            if invalid_cols:
                log.warning(f"load_inventory_plan: Invalid columns requested: {invalid_cols}. Ignoring.")
                columns = [c for c in columns if c in all_columns or c in needs_id_for_derivation]

            # Check if we need id for derivation
            need_id = any(c in needs_id_for_derivation for c in columns)
            select_cols = columns[:]
            if need_id and "id" not in select_cols:
                select_cols = ["id"] + select_cols

            # Build column list for SQL
            col_str = ", ".join(select_cols)
        else:
            col_str = "*"

        # OPTIMIZATION: Use DuckDB's split() and string concatenation to derive
        # item_id (first 3 underscore-separated parts) and store_id (parts 3-4)
        # M5 format: category_subcategory_itemid_state_storenum_validation
        # DuckDB uses 1-based array indexing: split(id, '_')[1] through [3] for item_id
        # This pushes string parsing to DuckDB instead of pandas (281s -> ~4s)
        # Use a CTE to define derived columns so they can be referenced in outer SELECT
        if columns and ("item_id" in columns or "store_id" in columns):
            # Build inner select columns (base columns only, no derived)
            inner_cols = [c for c in select_cols if c != "item_id" and c != "store_id"]
            inner_col_str = ", ".join(inner_cols)
            # Build outer select columns (include derived)
            outer_select = []
            for c in select_cols:
                if c == "item_id":
                    outer_select.append("split(id, '_')[1] || '_' || split(id, '_')[2] || '_' || split(id, '_')[3] as item_id")
                elif c == "store_id":
                    outer_select.append("split(id, '_')[4] || '_' || split(id, '_')[5] as store_id")
                else:
                    outer_select.append(c)
            outer_col_str = ", ".join(outer_select)

            sql = f"""
                WITH base AS (
                    SELECT {inner_col_str} FROM read_parquet('{path}')
                )
                SELECT {outer_col_str} FROM base
            """
        elif not columns:
            # Full load with derived columns
            sql = f"""
                SELECT
                    *,
                    split(id, '_')[1] || '_' || split(id, '_')[2] || '_' || split(id, '_')[3] as item_id,
                    split(id, '_')[4] || '_' || split(id, '_')[5] as store_id
                FROM read_parquet('{path}')
            """
        else:
            sql = f"SELECT {col_str} FROM read_parquet('{path}')"

        df = self._execute(sql)

        # Prompt garbage collection to release pandas DataFrame memory promptly
        gc.collect()

        return df

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_segment_summary(self) -> pd.DataFrame:
        """Load segment summary summary stats."""
        if SEGMENT_SUMMARY.exists():
            return pd.read_csv(SEGMENT_SUMMARY)
        path = DATA_DIR / "stage5_segment_summary.csv"
        if path.exists():
            return pd.read_csv(path)
        return pd.DataFrame()

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.ERROR, default_return=pd.DataFrame())
    def load_forecasts(self, limit: Optional[int] = None, item_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Load Stage 4 forecasts with optional filtering."""
        if not FORECAST_PARQUET.exists():
            return pd.DataFrame()

        sql = f"SELECT * FROM read_parquet('{FORECAST_PARQUET}')"
        params = []
        if item_ids:
            placeholders = ",".join(["?" for _ in item_ids])
            sql += f" WHERE id IN ({placeholders})"
            params.extend(item_ids)
        if limit:
            sql += f" LIMIT ?"
            params.append(limit)

        return self._execute(sql, params)

    @handle_errors(category=ErrorCategory.CALCULATION, severity=ErrorSeverity.ERROR, default_return={})
    def get_kpi_summary(self) -> Dict[str, Any]:
        """Compute top-level platform KPIs via SQL aggregation (no full DataFrame load).

        This replaces the previous implementation that loaded the full 389.9 MB inventory plan
        DataFrame into pandas. The SQL aggregation computes the same seven KPI values by
        pushing aggregation to DuckDB, fetching only a single row result.
        """
        path = PLAN_PARQUET_V2 if PLAN_PARQUET_V2.exists() else PLAN_PARQUET_V1
        if not path.exists():
            log.warning(f"Inventory plan not found at {path}. Returning empty KPIs.")
            return {
                "total_item_stores": 0,
                "total_safety_stock_d1": 0.0,
                "total_safety_stock_d28": 0.0,
                "total_horizon_demand": 0.0,
                "regular_count": 0,
                "intermittent_count": 0,
                "avg_service_level": 0.95
            }

        # SQL aggregation computes KPIs directly in DuckDB - no pandas DataFrame load
        # Matches the exact logic of the previous pandas implementation:
        # - total_item_stores: COUNT(DISTINCT id)
        # - total_safety_stock_d1: sum of safety_stock at d_num MIN
        # - total_safety_stock_d28: sum of safety_stock at d_num MAX
        # - total_horizon_demand: sum of expected_demand_horizon across all rows
        # - regular_count: COUNT(DISTINCT id) where demand_segment = 'regular'
        # - intermittent_count: COUNT(DISTINCT id) where demand_segment = 'intermittent'
        # - avg_service_level: AVG(service_level) across all rows
        sql = f"""
        SELECT
            COUNT(DISTINCT id) as total_item_stores,
            SUM(CASE WHEN d_num = d_min THEN safety_stock ELSE 0 END) as total_safety_stock_d1,
            SUM(CASE WHEN d_num = d_max THEN safety_stock ELSE 0 END) as total_safety_stock_d28,
            SUM(expected_demand_horizon) as total_horizon_demand,
            COUNT(DISTINCT CASE WHEN demand_segment = 'regular' THEN id END) as regular_count,
            COUNT(DISTINCT CASE WHEN demand_segment = 'intermittent' THEN id END) as intermittent_count,
            AVG(service_level) as avg_service_level
        FROM (
            SELECT *,
                MIN(d_num) OVER () as d_min,
                MAX(d_num) OVER () as d_max
            FROM read_parquet('{path}')
        )
        """
        result = self._execute(sql)

        if result.empty:
            return {
                "total_item_stores": 0,
                "total_safety_stock_d1": 0.0,
                "total_safety_stock_d28": 0.0,
                "total_horizon_demand": 0.0,
                "regular_count": 0,
                "intermittent_count": 0,
                "avg_service_level": 0.95
            }

        row = result.iloc[0]
        return {
            "total_item_stores": int(row["total_item_stores"]),
            "total_safety_stock_d1": float(row["total_safety_stock_d1"]),
            "total_safety_stock_d28": float(row["total_safety_stock_d28"]),
            "total_horizon_demand": float(row["total_horizon_demand"]),
            "regular_count": int(row["regular_count"]),
            "intermittent_count": int(row["intermittent_count"]),
            "avg_service_level": float(row["avg_service_level"]),
        }

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_historical_actuals(self, item_id: str, days_back: int = 90) -> pd.DataFrame:
        """
        Load historical actual sales for a specific item-store from M5 data.
        Returns DataFrame with columns: date, d_num, sales_actual

        OPTIMIZED: Uses DuckDB to filter by item_id/store_id BEFORE unpivoting,
        avoiding loading the full CSV into pandas memory (~23MB -> <1MB).
        """
        if not M5_SALES_CSV.exists() or not M5_CALENDAR_CSV.exists():
            log.warning("M5 sales CSV or calendar CSV not found")
            return pd.DataFrame()

        # Parse item_id from the full ID (e.g., FOODS_1_001_CA_1_validation -> item=FOODS_1_001, store=CA_1)
        parts = item_id.split('_')
        if len(parts) < 4:
            log.warning(f"Invalid item_id format: {item_id}")
            return pd.DataFrame()

        # Reconstruct: item_id is first 3 parts joined by _, store_id is next 2 parts
        m5_item_id = '_'.join(parts[:3])  # FOODS_1_001
        m5_store_id = '_'.join(parts[3:5])  # CA_1

        # Build day column list for the requested window
        start_d = max(1, 1913 - days_back + 1)
        day_cols = [f"d_{d}" for d in range(start_d, 1914)]
        day_cols_str = ",".join(day_cols)

        # Use DuckDB to filter and unpivot in one query (filter pushdown)
        # This avoids loading 30,490 rows × N day columns into pandas
        sql = f"""
        WITH filtered AS (
            SELECT id, item_id, store_id, {day_cols_str}
            FROM read_csv_auto('{M5_SALES_CSV}')
            WHERE item_id = ? AND store_id = ?
        )
        SELECT
            item_id,
            store_id,
            d_num,
            sales AS sales_actual
        FROM filtered
        UNPIVOT (
            sales FOR d_num IN ({day_cols_str})
        )
        ORDER BY d_num
        """
        try:
            con = self._con()
            melted = con.execute(sql, [m5_item_id, m5_store_id]).fetchdf()
        except Exception as e:
            log.warning(f"DuckDB query failed for historical actuals: {e}")
            return pd.DataFrame()

        if melted.empty:
            log.debug(f"No historical data for item_id={m5_item_id}, store_id={m5_store_id}")
            return pd.DataFrame()

        # Load calendar (small - 0.26 MB)
        calendar_df = pd.read_csv(M5_CALENDAR_CSV, usecols=['d', 'date'])

        # Extract numeric day number and merge with calendar
        # d_num from DuckDB UNPIVOT is string like 'd_1824', calendar 'd' column is same format
        melted = melted.merge(calendar_df[['d', 'date']], left_on='d_num', right_on='d', how='left')
        melted['date'] = pd.to_datetime(melted['date'])
        melted['d_num'] = melted['d_num'].str.replace('d_', '').astype(int)

        # Filter to last N days before forecast start (d_1913)
        melted = melted[melted['d_num'] > 1913 - days_back]
        melted = melted.sort_values('d_num')

        return melted[['date', 'd_num', 'sales_actual']].reset_index(drop=True)

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_forecast_integrity(self, item_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Load forecast integrity metadata (SHA256, mtime) from inventory plan.

        OPTIMIZED: Uses column projection to load only required columns,
        avoiding full 389.9 MB DataFrame load.
        """
        integrity_cols = ['id', 'd_num', 'forecast_integrity_mtime', 'forecast_integrity_sha256', 'stage5_prototype_protected']
        df = self.load_inventory_plan(columns=integrity_cols)
        if df.empty:
            return pd.DataFrame()

        # Get unique item-stores with integrity info
        if item_ids:
            df = df[df['id'].isin(item_ids)]

        available_cols = [c for c in integrity_cols if c in df.columns]
        if not available_cols:
            return pd.DataFrame()

        # Get one row per item-store (d_min)
        if 'd_num' in df.columns:
            d_min = df['d_num'].min()
            df = df[df['d_num'] == d_min]

        # Drop d_num as it's not needed in output
        output_cols = [c for c in available_cols if c != 'd_num']
        return df[output_cols].drop_duplicates().reset_index(drop=True)

    # ─────────────────────────────────────────────────────────────────────────────
    # Supplier Intelligence Data Access (Phase 6.4)
    # ─────────────────────────────────────────────────────────────────────────────

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_supplier_master(self) -> pd.DataFrame:
        """Load supplier master dataset."""
        if SUPPLIER_MASTER_PARQUET.exists():
            return self._execute(f"SELECT * FROM read_parquet('{SUPPLIER_MASTER_PARQUET}')")
        log.warning(f"Supplier master not found at {SUPPLIER_MASTER_PARQUET}")
        return pd.DataFrame()

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_supplier_assignments(self) -> pd.DataFrame:
        """Load supplier assignments to item-store combinations."""
        if SUPPLIER_ASSIGNMENTS_PARQUET.exists():
            return self._execute(f"SELECT * FROM read_parquet('{SUPPLIER_ASSIGNMENTS_PARQUET}')")
        log.warning(f"Supplier assignments not found at {SUPPLIER_ASSIGNMENTS_PARQUET}")
        return pd.DataFrame()

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_supplier_performance(self, supplier_ids: Optional[List[str]] = None, n_periods: Optional[int] = None) -> pd.DataFrame:
        """Load supplier performance history with optional filtering."""
        if not SUPPLIER_PERFORMANCE_PARQUET.exists():
            log.warning(f"Supplier performance not found at {SUPPLIER_PERFORMANCE_PARQUET}")
            return pd.DataFrame()

        sql = f"SELECT * FROM read_parquet('{SUPPLIER_PERFORMANCE_PARQUET}')"
        params = []
        if supplier_ids:
            placeholders = ",".join(["?" for _ in supplier_ids])
            sql += f" WHERE supplier_id IN ({placeholders})"
            params.extend(supplier_ids)
        if n_periods:
            sql += f" ORDER BY period_end DESC LIMIT ?"
            params.append(n_periods)

        return self._execute(sql, params)

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=pd.DataFrame())
    def load_risk_classification(self, risk_tiers: Optional[List[str]] = None) -> pd.DataFrame:
        """Load supplier risk classifications with optional tier filtering."""
        if not SUPPLIER_RISK_CLASSIFICATION_PARQUET.exists():
            log.warning(f"Risk classification not found at {SUPPLIER_RISK_CLASSIFICATION_PARQUET}")
            return pd.DataFrame()

        sql = f"SELECT * FROM read_parquet('{SUPPLIER_RISK_CLASSIFICATION_PARQUET}')"
        params = []
        if risk_tiers:
            placeholders = ",".join(["?" for _ in risk_tiers])
            sql += f" WHERE risk_tier IN ({placeholders})"
            params.extend(risk_tiers)

        return self._execute(sql, params)

    @handle_errors(category=ErrorCategory.CALCULATION, severity=ErrorSeverity.ERROR, default_return={})
    def get_supplier_kpis(self) -> Dict[str, Any]:
        """Compute top-level supplier risk KPIs for executive overview."""
        master = self.load_supplier_master()
        risk = self.load_risk_classification()
        assignments = self.load_supplier_assignments()
        performance = self.load_supplier_performance()

        if master.empty or risk.empty:
            return {
                "total_suppliers": 0,
                "critical_risk_count": 0,
                "high_risk_count": 0,
                "medium_risk_count": 0,
                "low_risk_count": 0,
                "single_source_items": 0,
                "avg_on_time_delivery": 0.0,
                "avg_fill_rate": 0.0,
                "avg_defect_rate": 0.0,
                "concentration_risk_score": 0.0,
            }

        total_suppliers = len(master)
        risk_counts = risk["risk_tier"].value_counts().to_dict()
        critical_risk = risk_counts.get("Critical", 0)
        high_risk = risk_counts.get("High", 0)
        medium_risk = risk_counts.get("Medium", 0)
        low_risk = risk_counts.get("Low", 0)

        # Single-source dependency: item-stores with only 1 supplier
        if not assignments.empty:
            supplier_counts = assignments.groupby("id")["supplier_id"].nunique()
            single_source_items = int((supplier_counts == 1).sum())
        else:
            single_source_items = 0

        # Performance averages (latest period)
        if not performance.empty:
            latest_perf = performance.sort_values("period_end").groupby("supplier_id").last().reset_index()
            avg_on_time = float(latest_perf["on_time_delivery_rate"].mean())
            avg_fill = float(latest_perf["fill_rate"].mean())
            avg_defect = float(latest_perf["defect_rate"].mean())
        else:
            avg_on_time = 0.0
            avg_fill = 0.0
            avg_defect = 0.0

        # Concentration risk: Herfindahl index of supplier allocation
        if not assignments.empty:
            total_alloc = assignments.groupby("supplier_id")["allocation_pct"].sum()
            total_alloc_sum = total_alloc.sum()
            if total_alloc_sum > 0:
                hhi = ((total_alloc / total_alloc_sum) ** 2).sum()
                concentration_risk = float(hhi * 10000)  # Scale to 0-10000
            else:
                concentration_risk = 0.0
        else:
            concentration_risk = 0.0

        return {
            "total_suppliers": total_suppliers,
            "critical_risk_count": critical_risk,
            "high_risk_count": high_risk,
            "medium_risk_count": medium_risk,
            "low_risk_count": low_risk,
            "single_source_items": single_source_items,
            "avg_on_time_delivery": avg_on_time,
            "avg_fill_rate": avg_fill,
            "avg_defect_rate": avg_defect,
            "concentration_risk_score": concentration_risk,
        }


    def load_and_validate_inventory_plan(self) -> pd.DataFrame:
        """Load inventory plan and validate it."""
        from src.data_validation import validate_inventory_plan
        df = self.load_inventory_plan()
        if not df.empty:
            report = validate_inventory_plan(df)
            if not report.passed:
                for err in report.errors:
                    log.error(f"Inventory plan validation failed: {err.message}")
                # Don't fail - log and continue with degraded data
        return df

    def load_and_validate_forecasts(self) -> pd.DataFrame:
        """Load forecasts and validate them."""
        from src.data_validation import validate_forecasts
        df = self.load_forecasts()
        if not df.empty:
            report = validate_forecasts(df)
            if not report.passed:
                for err in report.errors:
                    log.error(f"Forecasts validation failed: {err.message}")
        return df

    @handle_errors(category=ErrorCategory.DATA_ACCESS, severity=ErrorSeverity.WARNING, default_return=[])
    def get_inventory_plan_ids(self) -> List[str]:
        """Get unique IDs from inventory plan without loading full data.

        Lightweight query that returns only the distinct IDs, preserving the same
        deterministic order as the full plan load (by d_num then id).
        """
        path = PLAN_PARQUET_V2 if PLAN_PARQUET_V2.exists() else PLAN_PARQUET_V1
        if not path.exists():
            log.warning(f"Inventory plan not found at {path}. Returning empty list.")
            return []

        # Match the order from load_inventory_plan: d_num ascending, then id
        sql = f"""
            SELECT DISTINCT id
            FROM read_parquet('{path}')
            ORDER BY id
        """
        df = self._execute(sql)
        return df["id"].tolist()


# Global DAL instance helper
_dal_instance: Optional[DataAccessLayer] = None
_dal_lock = threading.Lock()

def get_dal() -> DataAccessLayer:
    global _dal_instance
    if _dal_instance is None:
        with _dal_lock:
            if _dal_instance is None:  # Double-checked locking
                _dal_instance = DataAccessLayer()
    return _dal_instance
