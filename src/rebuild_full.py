#!/usr/bin/env python3
"""
Rebuild the full M5 processed dataset from raw, using the LEAKAGE-FREE feature
engineering (shift-before-roll) from src/data_pipeline.py.

Design (resume-safe, memory-efficient, no list accumulation):
- Reads sales in chunks of 500 item-stores (streaming, never accumulates all chunks).
- Each chunk: melt -> merge calendar -> merge prices (missing price = NULL) -> engineer features.
- Validates the chunk (schema, row count, key non-null cols, expected ids) BEFORE checkpointing.
- Writes each completed chunk to its own Parquet file under data/processed/chunks_rebuild/.
- Updates a rebuild-specific manifest + checkpoint only after a chunk is written+validated.
- Combines all chunks into a single sales_features.parquet via streaming ParquetWriter append.
- Can be re-run after interruption: skips already-completed chunks.

Does NOT delete or rename any existing files. Uses its own checkpoint files so the
original checkpoints are preserved untouched. The sample parquet is never touched.
"""
import json
import gc
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# Reuse the fixed pipeline components (module guard prevents main() from running).
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from data_pipeline import (
    load_calendar, load_prices, melt_sales_chunked,
    merge_with_calendar, merge_with_prices, engineer_features,
    ARROW_SCHEMA, PROCESSED_DIR, CHECKPOINT_DIR,
)

ROOT = Path(__file__).resolve().parent
CHUNKS_DIR = PROCESSED_DIR / "chunks_rebuild"
REBUILD_MANIFEST = CHECKPOINT_DIR / "rebuild_manifest.json"
REBUILD_CHECKPOINT = CHECKPOINT_DIR / "rebuild_processed_ids.json"
OUTPUT = PROCESSED_DIR / "sales_features_rebuilt.parquet"

EXPECTED_ROWS = 58_327_370
EXPECTED_IDS = 30_490
DAYS_PER_ID = 1_913


def load_json(path, default):
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return default


def save_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


def validate_chunk(df: pd.DataFrame, expected_ids: set) -> int:
    """Validate chunk before checkpointing. Returns row count."""
    if len(df) == 0:
        raise ValueError("Chunk has 0 rows")
    for col in ["id", "item_id", "store_id", "d", "d_num", "sales", "date"]:
        if df[col].isna().any():
            raise ValueError(f"Column '{col}' contains nulls in chunk")
    ids = set(df["id"].unique())
    if not expected_ids.issubset(ids):
        missing = expected_ids - ids
        raise ValueError(f"Chunk missing expected ids: {list(missing)[:5]}")
    id_counts = df["id"].value_counts()
    bad = id_counts[id_counts != DAYS_PER_ID]
    if len(bad):
        raise ValueError(f"ids with != {DAYS_PER_ID} days: {bad.head().to_dict()}")
    return len(df)


def main():
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading reference data...")
    calendar = load_calendar()
    prices = load_prices()
    print(f"Calendar: {len(calendar)} rows, {calendar['wm_yr_wk'].nunique()} weeks")
    print(f"Prices: {len(prices)} rows, {prices['item_id'].nunique()} items, {prices['store_id'].nunique()} stores")

    manifest = load_json(REBUILD_MANIFEST, {
        "total_rows": 0, "chunks_done": 0, "unique_ids": 0,
        "start_time": str(pd.Timestamp.now()), "last_update": None,
    })
    done_ids = set(load_json(REBUILD_CHECKPOINT, []))

    total_rows = manifest["total_rows"]
    chunks_done = manifest["chunks_done"]

    print(f"Resuming: {len(done_ids)} ids done, {chunks_done} chunks, {total_rows:,} rows")

    for sales_chunk in melt_sales_chunked(chunksize=500):
        chunk_ids = set(sales_chunk["id"].unique())
        if chunk_ids.issubset(done_ids):
            print(f"Skipping already-complete chunk: {len(chunk_ids)} ids")
            chunks_done += 1
            manifest["chunks_done"] = chunks_done
            manifest["last_update"] = str(pd.Timestamp.now())
            save_json(REBUILD_MANIFEST, manifest)
            continue

        new_ids = chunk_ids - done_ids
        if len(new_ids) < len(chunk_ids):
            sales_chunk = sales_chunk[sales_chunk["id"].isin(new_ids)]
            print(f"  Processing {len(new_ids)} new ids (skipping {len(chunk_ids)-len(new_ids)} done)")
        chunks_done += 1
        print(f"Chunk {chunks_done}: {len(sales_chunk):,} rows, {len(new_ids)} new ids")

        merged = merge_with_calendar(sales_chunk, calendar)
        merged = merge_with_prices(merged, prices)
        merged = engineer_features(merged)

        rows = validate_chunk(merged, new_ids)

        table = pa.Table.from_pandas(merged, schema=ARROW_SCHEMA, preserve_index=False)
        chunk_path = CHUNKS_DIR / f"chunk_{chunks_done:04d}.parquet"
        pq.write_table(table, chunk_path, compression="snappy", write_statistics=True)

        # Read back to validate file integrity
        pf = pq.ParquetFile(chunk_path)
        assert pf.metadata.num_rows == rows, "row count mismatch after write"
        assert pf.schema_arrow == ARROW_SCHEMA, "schema mismatch"

        done_ids.update(new_ids)
        total_rows += rows
        unique_ids = len(done_ids)
        manifest.update({
            "total_rows": total_rows,
            "chunks_done": chunks_done,
            "unique_ids": unique_ids,
            "last_update": str(pd.Timestamp.now()),
        })
        save_json(REBUILD_CHECKPOINT, sorted(list(done_ids)))
        save_json(REBUILD_MANIFEST, manifest)

        print(f"  wrote+validated {rows:,} rows | total {total_rows:,} | unique ids {unique_ids}")
        del sales_chunk, merged, table
        gc.collect()

    # Combine into single output file (streaming append, no list accumulation)
    print(f"\nCombining chunks into {OUTPUT}")
    chunk_files = sorted(CHUNKS_DIR.glob("chunk_*.parquet"))
    writer = None
    combined = 0
    try:
        for i, cf in enumerate(chunk_files, 1):
            t = pq.read_table(cf)
            if writer is None:
                writer = pq.ParquetWriter(OUTPUT, t.schema, compression="snappy", write_statistics=True)
            writer.write_table(t)
            combined += t.num_rows
            del t
            if i % 10 == 0 or i == len(chunk_files):
                print(f"  combined {i}/{len(chunk_files)}, {combined:,} rows")
    finally:
        if writer:
            writer.close()

    print(f"\nREBUILD DONE: {combined:,} rows, {unique_ids} unique ids, {chunks_done} chunks")
    assert combined == EXPECTED_ROWS, f"row count {combined} != {EXPECTED_ROWS}"
    assert unique_ids == EXPECTED_IDS, f"unique ids {unique_ids} != {EXPECTED_IDS}"
    print("Row count and unique-id count match expected full dimensions.")


if __name__ == "__main__":
    main()
