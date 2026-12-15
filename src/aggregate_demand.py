import os
import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

INPUT_PARQUET = "data/processed/sales_features_rebuilt.parquet"
OUTPUT_DIR = "data/processed/forecasting"

def run_aggregation():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    con = duckdb.connect()
    con.execute("PRAGMA memory_limit='4GB'")
    con.execute("PRAGMA threads=4")

    print("Building L1: Store x Department daily aggregation...")
    con.execute(f"""
        CREATE OR REPLACE TABLE l1_store_dept AS
        SELECT store_id, dept_id, cat_id, d, d_num, date,
               SUM(sales) as sales,
               COUNT(DISTINCT id) as n_skus,
               AVG(sell_price) as mean_price
        FROM read_parquet('{INPUT_PARQUET}')
        GROUP BY store_id, dept_id, cat_id, d, d_num, date
    """)
    l1_count = con.execute("SELECT COUNT(*) FROM l1_store_dept").fetchone()[0]
    print(f"L1 rows: {l1_count}")
    con.execute(f"COPY l1_store_dept TO '{OUTPUT_DIR}/aggregated_history_l1_store_dept.parquet' (FORMAT PARQUET)")

    print("Building L2: Store x Category daily aggregation...")
    con.execute(f"""
        CREATE OR REPLACE TABLE l2_store_cat AS
        SELECT store_id, cat_id, d, d_num, date,
               SUM(sales) as sales,
               COUNT(DISTINCT dept_id) as n_depts,
               COUNT(DISTINCT id) as n_skus,
               AVG(sell_price) as mean_price
        FROM read_parquet('{INPUT_PARQUET}')
        GROUP BY store_id, cat_id, d, d_num, date
    """)
    l2_count = con.execute("SELECT COUNT(*) FROM l2_store_cat").fetchone()[0]
    print(f"L2 rows: {l2_count}")
    con.execute(f"COPY l2_store_cat TO '{OUTPUT_DIR}/aggregated_history_l2_store_cat.parquet' (FORMAT PARQUET)")

    print("Building L4: National and Store-wide rollups...")
    # National Department
    con.execute(f"""
        CREATE OR REPLACE TABLE nat_dept AS
        SELECT dept_id, cat_id, d, d_num, date,
               SUM(sales) as sales
        FROM read_parquet('{INPUT_PARQUET}')
        GROUP BY dept_id, cat_id, d, d_num, date
    """)
    # National Category
    con.execute(f"""
        CREATE OR REPLACE TABLE nat_cat AS
        SELECT cat_id, d, d_num, date,
               SUM(sales) as sales
        FROM read_parquet('{INPUT_PARQUET}')
        GROUP BY cat_id, d, d_num, date
    """)
    # Store-wide
    con.execute(f"""
        CREATE OR REPLACE TABLE store_wide AS
        SELECT store_id, d, d_num, date,
               SUM(sales) as sales
        FROM read_parquet('{INPUT_PARQUET}')
        GROUP BY store_id, d, d_num, date
    """)

    # Export rollups
    con.execute(f"COPY nat_dept TO '{OUTPUT_DIR}/aggregated_history_national_dept.parquet' (FORMAT PARQUET)")
    con.execute(f"COPY nat_cat TO '{OUTPUT_DIR}/aggregated_history_national_cat.parquet' (FORMAT PARQUET)")
    con.execute(f"COPY store_wide TO '{OUTPUT_DIR}/aggregated_history_store_wide.parquet' (FORMAT PARQUET)")

    # Reconciliation check: do L1 sums equal L2 sums within stores?
    recon_check = con.execute("""
        SELECT
            SUM(ABS(l2.sales - l1_sum.total_sales)) as diff
        FROM l2_store_cat l2
        JOIN (
            SELECT store_id, cat_id, d_num, SUM(sales) as total_sales
            FROM l1_store_dept
            GROUP BY store_id, cat_id, d_num
        ) l1_sum ON l2.store_id = l1_sum.store_id AND l2.cat_id = l1_sum.cat_id AND l2.d_num = l1_sum.d_num
    """).fetchone()[0]
    print(f"Hierarchy reconciliation discrepancy (L1 sum vs L2): {recon_check}")

    con.close()
    print("Phase 1 aggregation complete successfully!")

if __name__ == "__main__":
    run_aggregation()
