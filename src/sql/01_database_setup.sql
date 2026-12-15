-- ============================================================================
-- Stage 3: Database Setup
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Sets up DuckDB database configuration, memory limits, temp directory,
-- and registers the 61 verified Parquet chunks as a unified base view/table.
-- ============================================================================

-- Configure DuckDB memory and threads for an 8 GB RAM environment
PRAGMA memory_limit='4GB';
PRAGMA threads=4;

-- Create external view over the 61 verified chunk Parquet files
CREATE OR REPLACE VIEW v_chunk_sales AS
SELECT * FROM read_parquet('data/processed/chunks_rebuild/chunk_*.parquet');

-- Verify basic accessibility and record count (returns 58,327,370 rows)
-- SELECT count(*) AS total_rows FROM v_chunk_sales;
