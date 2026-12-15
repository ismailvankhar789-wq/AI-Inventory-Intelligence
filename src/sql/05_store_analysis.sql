-- ============================================================================
-- Stage 3: Store & State Performance Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Sales by Store
-- 2. Sales by State
-- 3. Store comparisons
-- 4. Category performance across stores
-- ============================================================================

-- 1. Sales by Store
CREATE OR REPLACE VIEW q5_store_performance AS
SELECT
    store_id,
    state_id,
    count(DISTINCT item_id) AS unique_items,
    count(DISTINCT id) AS unique_item_stores,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales_per_item
FROM fact_sales
GROUP BY store_id, state_id
ORDER BY total_estimated_revenue DESC;

-- 2. Sales by State
CREATE OR REPLACE VIEW q5_state_performance AS
SELECT
    state_id,
    count(DISTINCT store_id) AS total_stores,
    count(DISTINCT id) AS unique_item_stores,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales
FROM fact_sales
GROUP BY state_id
ORDER BY total_estimated_revenue DESC;

-- 3. Category Performance across Stores
CREATE OR REPLACE VIEW q5_store_category_performance AS
SELECT
    store_id,
    state_id,
    cat_id,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales
FROM fact_sales
GROUP BY store_id, state_id, cat_id
ORDER BY store_id, total_estimated_revenue DESC;
