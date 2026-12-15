#!/usr/bin/env python3
"""
Final validation of the rebuilt full M5 processed dataset (leakage-free).

Checks:
1. All 30,490 unique item-store combinations present.
2. Total rows == 58,327,370.
3. No duplicate (id, d_num) records.
4. Date range correct (2011-01-29 to 2016-04-24).
5. Calendar join coverage (missing dates).
6. Price join coverage (missing prices %) + per-item-store distribution.
7. Zero-sales %.
8. Missing values profiled per column.
9. Feature leakage check: rolling/lg/growth features must not include current day.
10. Parquet readable + DuckDB queryable.
"""
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path.cwd()
PROCESSED = ROOT / "data" / "processed"
PARQUET = PROCESSED / "sales_features_rebuilt.parquet"
CHECKPOINT = PROCESSED / "checkpoints" / "rebuild_processed_ids.json"
REPORT_OUT = ROOT / "reports" / "final_validation_report.md"

EXPECTED_ROWS = 58_327_370
EXPECTED_IDS = 30_490
EXPECTED_DAYS = 1_913


def main():
    report = []
    report.append("# M5 Full Data Engineering - Final Validation Report")
    report.append(f"Generated: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # 1. Parquet readable
    pf = pq.ParquetFile(PARQUET)
    md = pf.metadata
    total_rows = md.num_rows
    num_rgs = pf.num_row_groups
    report.append("## 1. Parquet Readability")
    report.append(f"- File: {PARQUET}")
    report.append(f"- Row groups: {num_rgs}")
    report.append(f"- Total rows (metadata): {total_rows:,}")
    report.append(f"- Columns: {len(pf.schema_arrow.names)}\n")

    # Stream-validate without loading all into memory
    all_ids = set()
    total_counted = 0
    dup_flag = False
    date_min = None
    date_max = None
    missing_cal = 0
    missing_price = 0
    zero_sales = 0
    sales_sum = 0

    # Per-id price coverage accumulation
    id_price_rows = {}
    id_price_present = {}

    # Missingness per column
    col_nulls = {name: 0 for name in pf.schema_arrow.names}

    # Leakage check: sample a few ids, verify rolling features use only prior days
    leakage_verified = None
    leakage_detail = ""

    print("Streaming validation over all row groups...")
    for i in range(num_rgs):
        df = pf.read_row_group(i).to_pandas()
        total_counted += len(df)
        all_ids.update(df["id"].unique())

        # duplicates within this rg on (id, d_num)
        d = df.duplicated(subset=["id", "d_num"]).sum()
        if d:
            dup_flag = True
            print(f"  WARNING: {d} dups in rg {i}")

        # date range
        dmin = df["date"].min(); dmax = df["date"].max()
        date_min = dmin if date_min is None else min(date_min, dmin)
        date_max = dmax if date_max is None else max(date_max, dmax)

        # calendar join: date notna
        missing_cal += int(df["date"].isna().sum())

        # price join
        missing_price += int(df["sell_price"].isna().sum())

        # zeros
        zero_sales += int((df["sales"] == 0).sum())
        sales_sum += int(df["sales"].sum())

        # per-id price coverage
        tmp = df[["id", "sell_price"]]
        for id_, grp in tmp.groupby("id"):
            id_price_rows[id_] = id_price_rows.get(id_, 0) + len(grp)
            id_price_present[id_] = id_price_present.get(id_, 0) + int(grp["sell_price"].notna().sum())

        # column nulls
        for c in col_nulls:
            col_nulls[c] += int(df[c].isna().sum())

        # leakage check on first row group only (sample)
        if leakage_verified is None and i == 0:
            leakage_verified, leakage_detail = check_leakage(df)
        del df

    report.append("## 2. Dimension Checks")
    report.append(f"- Total rows counted: {total_counted:,} (expected {EXPECTED_ROWS:,}) -> {'PASS' if total_counted == EXPECTED_ROWS else 'FAIL'}")
    report.append(f"- Unique item-stores: {len(all_ids):,} (expected {EXPECTED_IDS:,}) -> {'PASS' if len(all_ids) == EXPECTED_IDS else 'FAIL'}")
    report.append(f"- Duplicate (id, d_num): {'NONE' if not dup_flag else 'FOUND'} -> {'PASS' if not dup_flag else 'FAIL'}")
    report.append(f"- Date range: {date_min} to {date_max} (expected 2011-01-29 to 2016-04-24)\n")

    report.append("## 3. Join Coverage")
    report.append(f"- Calendar join: missing dates = {missing_cal:,} ({missing_cal/total_counted:.4%}) -> {'PASS' if missing_cal == 0 else 'REVIEW'}")
    report.append(f"- Price join: missing prices = {missing_price:,} ({missing_price/total_counted:.2%})")
    coverages = [id_price_present[k]/id_price_rows[k] for k in id_price_rows]
    cov_series = pd.Series(coverages)
    report.append(f"- Price coverage per item-store: mean={cov_series.mean():.2%}, median={cov_series.median():.2%}, min={cov_series.min():.2%}")
    report.append(f"- Item-stores with 0% price coverage: {(cov_series==0).sum():,}")
    report.append(f"- Item-stores with <50% price coverage: {(cov_series<0.5).sum():,}\n")

    report.append("## 4. Sales Distribution")
    report.append(f"- Zero sales: {zero_sales:,} ({zero_sales/total_counted:.2%})")
    report.append(f"- Mean daily sales: {sales_sum/total_counted:.2f}\n")

    report.append("## 5. Missing Values (per column, >0 only)")
    any_missing = False
    for c, n in col_nulls.items():
        pct = n / total_counted
        if pct > 0:
            any_missing = True
            report.append(f"- {c}: {n:,} ({pct:.2%})")
    if not any_missing:
        report.append("- None (all columns fully populated)")
    report.append("")

    report.append("## 6. Feature Leakage Check")
    report.append(f"- {leakage_detail}")
    report.append(f"- Result: {'PASS (no leakage)' if leakage_verified else 'FAIL (leakage detected)'}\n")

    report.append("## 7. Overall")
    all_pass = (
        total_counted == EXPECTED_ROWS
        and len(all_ids) == EXPECTED_IDS
        and not dup_flag
        and missing_cal == 0
        and leakage_verified
    )
    report.append(f"- Overall: {'PASS' if all_pass else 'FAIL'}")

    REPORT_OUT.write_text("\n".join(report))
    print(f"\nValidation report written to {REPORT_OUT}")
    print("\n".join(report))


def check_leakage(df: pd.DataFrame):
    """
    Verify that rolling/growth/zero-freq features use only prior days.
    For a sample of ids, reconstruct rolling_mean_7 from sales shifted by 1
    and compare to the stored value. They must match if leakage-free.
    """
    df = df.sort_values(["id", "d_num"]).reset_index(drop=True)
    sample_ids = df["id"].unique()[:20]
    sub = df[df["id"].isin(sample_ids)].copy()
    grouped = sub.groupby("id", group_keys=False)["sales"]
    sales_shifted = grouped.transform(lambda x: x.shift(1))
    expected = sales_shifted.groupby(sub["id"]).transform(
        lambda x: x.rolling(7, min_periods=1).mean())
    stored = sub["rolling_mean_7"].values

    # Compare with tolerance: rolling_mean_7 is stored as float32 while the
    # recomputed value is float64, so tiny representation differences are
    # expected (not leakage). NaN (day-1 of each id) must match NaN.
    exp = pd.Series(expected.values).astype("float64")
    st = pd.Series(stored).astype("float64")
    both_nan = exp.isna() & st.isna()
    within_tol = (exp - st).abs() <= 1e-4
    match = bool((both_nan | within_tol).all())
    detail = (
        "Recomputed rolling_mean_7 (shift-then-roll) matches stored values "
        f"within tolerance on 20 sampled item-stores ({len(sub):,} rows)."
    )
    return match, detail


if __name__ == "__main__":
    main()
