#!/usr/bin/env python3
"""
Fix data leakage in the already-built full parquet.

The existing sales_features.parquet has correct joins (calendar + prices) but
leaky demand features: rolling_mean_7/28, rolling_std_7/28, sales_growth and
zero_freq were computed WITHOUT shifting sales first, so the current day's
sales leaked into features meant to be known at t-1.

This script streams the parquet row-group by row-group (each row-group holds
complete 1,913-day series for ~500 item-stores), recomputes the 6
leakage-affected features with shift-before-roll, writes validated per-chunk
Parquet files, then combines them into a single queryable sales_features.parquet.

No list accumulation, no full-dataset rewrite, resume-safe via manifest.
"""
import json
import gc
from pathlib import Path
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path.cwd()
PROCESSED = ROOT / "data" / "processed"
INPUT = PROCESSED / "sales_features.parquet"
CHUNKS_DIR = PROCESSED / "chunks_leakfix"
CHECKPOINT_DIR = PROCESSED / "checkpoints"
MANIFEST_FILE = CHECKPOINT_DIR / "manifest_leakfix.json"
CHECKPOINT_FILE = CHECKPOINT_DIR / "processed_ids_leakfix.json"
OUTPUT = PROCESSED / "sales_features.parquet"

ARROW_SCHEMA = pa.schema([
    ('id', pa.string()), ('item_id', pa.string()), ('dept_id', pa.string()),
    ('cat_id', pa.string()), ('store_id', pa.string()), ('state_id', pa.string()),
    ('d', pa.string()), ('d_num', pa.int32()), ('sales', pa.int32()),
    ('date', pa.timestamp('us')), ('wm_yr_wk', pa.int32()), ('weekday', pa.string()),
    ('wday', pa.int8()), ('month', pa.int8()), ('year', pa.int16()),
    ('event_name_1', pa.string()), ('event_type_1', pa.string()),
    ('event_name_2', pa.string()), ('event_type_2', pa.string()),
    ('snap_CA', pa.int8()), ('snap_TX', pa.int8()), ('snap_WI', pa.int8()),
    ('sell_price', pa.float32()),
    ('rolling_mean_7', pa.float32()), ('rolling_mean_28', pa.float32()),
    ('rolling_std_7', pa.float32()), ('rolling_std_28', pa.float32()),
    ('sales_growth', pa.float32()), ('is_zero', pa.int8()), ('zero_freq', pa.float32()),
    ('sales_lag_1', pa.float32()), ('sales_lag_7', pa.float32()),
    ('sales_lag_28', pa.float32()),
    ('price_change', pa.float32()), ('price_pct_change', pa.float32()),
    ('price_rolling_mean_4', pa.float32()), ('price_rolling_std_4', pa.float32()),
    ('is_weekend', pa.int8()), ('is_month_start', pa.int8()),
    ('is_month_end', pa.int8()), ('quarter', pa.int8()),
    ('has_event', pa.int8()), ('snap', pa.int8()),
])

EXPECTED_ROWS = 58_327_370
EXPECTED_IDS = 30_490
DAYS_PER_ID = 1_913


def load_json(path, default):
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return default


def save_json(path, obj):
    with open(path, 'w') as f:
        json.dump(obj, f, indent=2)


def recompute_features(df: pd.DataFrame) -> pd.DataFrame:
    """Recompute the 6 leakage-affected features, shift-before-roll."""
    df = df.sort_values(['id', 'd_num']).reset_index(drop=True)

    # Prior-only sales series (shift by 1 day)
    sales = df.groupby('id', group_keys=False)['sales']
    sales_shifted = sales.transform(lambda x: x.shift(1))

    # Rolling over PRIOR days only
    g = sales_shifted.groupby(df['id'])
    df['rolling_mean_7'] = g.transform(lambda x: x.rolling(7, min_periods=1).mean())
    df['rolling_mean_28'] = g.transform(lambda x: x.rolling(28, min_periods=1).mean())
    df['rolling_std_7'] = g.transform(lambda x: x.rolling(7, min_periods=1).std()).fillna(0)
    df['rolling_std_28'] = g.transform(lambda x: x.rolling(28, min_periods=1).std()).fillna(0)

    # Sales growth over prior sales only
    df['sales_growth'] = g.transform(lambda x: x.pct_change(7)).fillna(0)
    df['sales_growth'] = df['sales_growth'].replace([float('inf'), -float('inf')], 0)

    # is_zero at current date; zero_freq = expanding mean of is_zero up to PRIOR day
    df['is_zero'] = (df['sales'] == 0).astype(int)
    df['zero_freq'] = df.groupby('id', group_keys=False)['is_zero'].transform(
        lambda x: x.shift(1).expanding().mean()).fillna(0)

    return df


def main():
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)

    manifest = load_json(MANIFEST_FILE, {
        'total_rows': 0, 'chunks_done': 0, 'unique_ids': 0,
        'start_time': str(pd.Timestamp.now()), 'last_update': None,
    })
    done_ids = set(load_json(CHECKPOINT_FILE, []))

    pf = pq.ParquetFile(INPUT)
    total_rgs = pf.num_row_groups
    print(f"Input parquet: {pf.metadata.num_rows:,} rows, {total_rgs} row groups")

    total_rows = manifest['total_rows']
    chunks_done = manifest['chunks_done']
    unique_ids = len(done_ids)

    for rg_idx in range(total_rgs):
        # Build expected ids for this row-group from metadata? Just read.
        if rg_idx < chunks_done:
            continue

        print(f"[rg {rg_idx+1}/{total_rgs}] reading row group...")
        df = pf.read_row_group(rg_idx).to_pandas()
        ids_in_rg = set(df['id'].unique())
        if ids_in_rg.issubset(done_ids):
            print(f"  skipping (already done): {len(ids_in_rg)} ids")
            chunks_done += 1
            manifest['chunks_done'] = chunks_done
            save_json(MANIFEST_FILE, manifest)
            continue

        print(f"  {len(df):,} rows, {len(ids_in_rg)} ids -> recomputing features")
        df = recompute_features(df)

        # Validate
        assert df['id'].notna().all() and df['d_num'].notna().all() and df['sales'].notna().all()
        assert df['date'].notna().all()
        # Each id should have 1913 days
        id_counts = df['id'].value_counts()
        bad = id_counts[id_counts != DAYS_PER_ID]
        if len(bad):
            raise ValueError(f"rg {rg_idx}: ids with != {DAYS_PER_ID} days: {bad.head().to_dict()}")

        table = pa.Table.from_pandas(df, schema=ARROW_SCHEMA, preserve_index=False)
        chunk_path = CHUNKS_DIR / f"chunk_{rg_idx:04d}.parquet"
        pq.write_table(table, chunk_path, compression='snappy', write_statistics=True)

        # Read back to validate file integrity
        pf2 = pq.ParquetFile(chunk_path)
        assert pf2.metadata.num_rows == len(df), "row count mismatch after write"
        assert pf2.schema_arrow == ARROW_SCHEMA, "schema mismatch"

        done_ids.update(ids_in_rg)
        total_rows += len(df)
        unique_ids = len(done_ids)
        chunks_done += 1

        manifest.update({
            'total_rows': total_rows, 'chunks_done': chunks_done,
            'unique_ids': unique_ids, 'last_update': str(pd.Timestamp.now()),
        })
        save_json(CHECKPOINT_FILE, sorted(list(done_ids)))
        save_json(MANIFEST_FILE, manifest)

        print(f"  wrote+validated {len(df):,} rows | total {total_rows:,} | ids {unique_ids}")
        del df, table
        gc.collect()

    # Combine into single output file
    print(f"\nCombining {chunks_done} chunks into {OUTPUT}")
    chunk_files = sorted(CHUNKS_DIR.glob("chunk_*.parquet"))
    writer = None
    combined = 0
    try:
        for i, cf in enumerate(chunk_files, 1):
            t = pq.read_table(cf)
            if writer is None:
                writer = pq.ParquetWriter(OUTPUT, t.schema, compression='snappy', write_statistics=True)
            writer.write_table(t)
            combined += t.num_rows
            del t
            if i % 10 == 0 or i == len(chunk_files):
                print(f"  combined {i}/{len(chunk_files)}, {combined:,} rows")
    finally:
        if writer:
            writer.close()

    print(f"\nDONE: combined {combined:,} rows, {unique_ids} unique ids, {chunks_done} chunks")
    assert combined == EXPECTED_ROWS, f"row count {combined} != {EXPECTED_ROWS}"
    assert unique_ids == EXPECTED_IDS, f"unique ids {unique_ids} != {EXPECTED_IDS}"
    print("Row count and unique-id count match expected full dimensions.")


if __name__ == "__main__":
    main()
