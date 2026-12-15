"""
Stage 3: Build DuckDB Analytics Layer for AI-Powered Inventory & Demand Intelligence
=================================================================================

Connects to local DuckDB database `data/processed/inventory_analytics.duckdb`.
Registers the 61 verified Stage 2 Parquet chunks as a base view, then executes
all 8 analytical SQL scripts located under `src/sql/`.

Designed for 8 GB RAM machines:
- Uses DuckDB direct Parquet querying (no pandas loading).
- Configures memory_limit and threads for safe local operation.
- Idempotent: safe to rerun (CREATE OR REPLACE VIEW).

Never modifies or deletes verified chunk Parquet files.
"""
import logging
import os
import sys
from pathlib import Path

import duckdb

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
SQL_DIR = SRC_DIR / "sql"
DATA_DIR = ROOT / "data" / "processed"
CHUNKS_GLOB = str(DATA_DIR / "chunks_rebuild" / "chunk_*.parquet")
DUCKDB_PATH = DATA_DIR / "inventory_analytics.duckdb"
LOG_PATH = DATA_DIR / "build_analytics.log"

# Ensure directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_PATH, mode="w"),
    ],
)
log = logging.getLogger("build_analytics")

# ----------------------------------------------------------------------------
# SQL scripts ordered by dependency
# ----------------------------------------------------------------------------
SQL_SCRIPTS = [
    "01_database_setup.sql",
    "02_analytical_views.sql",
    "03_sales_performance.sql",
    "04_product_analysis.sql",
    "05_store_analysis.sql",
    "06_demand_analysis.sql",
    "07_price_analysis.sql",
    "08_calendar_analysis.sql",
]


def execute_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Execute every statement in a .sql file sequentially."""
    sql_text = path.read_text(encoding="utf-8")
    statements = [s.strip() for s in sql_text.split(";") if s.strip()]
    for stmt in statements:
        con.execute(stmt)


def validate_core_counts(con: duckdb.DuckDBPyConnection) -> None:
    """Verify source chunk accessibility and core dimensions."""
    rows = con.execute("SELECT count(*) AS total_rows FROM v_chunk_sales").fetchone()[0]
    uniq_ids = con.execute("SELECT count(DISTINCT id) FROM v_chunk_sales").fetchone()[0]
    uniq_dates = con.execute("SELECT count(DISTINCT date) FROM v_chunk_sales").fetchone()[0]
    log.info("VALIDATION | total_rows=%d | unique_item_stores=%d | unique_dates=%d",
             rows, uniq_ids, uniq_dates)
    assert rows == 58_327_370, f"Expected 58,327,370 rows, got {rows:,}"
    assert uniq_ids == 30_490, f"Expected 30,490 unique ids, got {uniq_ids:,}"
    log.info("VALIDATION | Core counts match expected Stage 2 dimensions.")


def validate_views(con: duckdb.DuckDBPyConnection) -> None:
    """Execute a quick sample query against each analytical view to confirm they run."""
    sample_views = [
        "dim_product", "dim_calendar", "dim_store", "fact_sales", "fact_prices",
        "q3_overall_summary", "q3_daily_sales_trend", "q3_weekly_sales_trend",
        "q3_monthly_sales", "q4_top_selling_items", "q4_category_performance",
        "q4_item_global_performance", "q5_store_performance", "q5_state_performance",
        "q5_store_category_performance", "q6_demand_behaviour",
        "q6_demand_pattern_summary", "q7_price_by_category", "q7_price_volatility",
        "q8_weekday_vs_weekend", "q8_event_vs_nonevent", "q8_snap_analysis",
    ]
    for view in sample_views:
        try:
            con.execute(f"SELECT count(*) FROM {view}").fetchone()[0]
            log.info("VIEW_OK | %s executes successfully", view)
        except Exception as exc:
            log.error("VIEW_FAIL | %s execution failed: %s", view, exc)


def main() -> None:
    log.info("=" * 60)
    log.info("Stage 3 Analytics Build — START")
    log.info("=" * 60)

    log.info("Root directory: %s", ROOT)
    log.info("DuckDB database: %s", DUCKDB_PATH)

    # Connect (creates file if missing)
    con = duckdb.connect(str(DUCKDB_PATH))

    try:
        # Configure DuckDB locally
        con.execute("PRAGMA memory_limit='4GB'")
        con.execute("PRAGMA threads=4")
        log.info("DuckDB configured: memory_limit=4GB, threads=4")

        # Execute SQL scripts
        for script_name in SQL_SCRIPTS:
            script_path = SQL_DIR / script_name
            if not script_path.exists():
                log.error("Missing SQL script: %s", script_path)
                continue
            log.info("Executing %s ...", script_name)
            execute_sql_file(con, script_path)
            log.info("Completed %s", script_name)

        # Validate
        validate_core_counts(con)
        validate_views(con)

        # Report view list
        views = con.execute("SHOW TABLES").fetchall()
        log.info("Total tables/views in database: %d", len(views))

        log.info("=" * 60)
        log.info("Stage 3 Analytics Build — COMPLETE")
        log.info("=" * 60)

    finally:
        con.close()


if __name__ == "__main__":
    main()
