-- ============================================================================
-- Stage 3: Product Performance Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Best-selling item-store combinations (Top 50)
-- 2. Lowest-selling item-store combinations (Bottom 50 / slow movers)
-- 3. Category & Department performance summary
-- 4. Product demand trends over time
-- ============================================================================

-- 1. Best-selling item-store combinations
CREATE OR REPLACE VIEW q4_top_selling_items AS
SELECT
    id,
    item_id,
    dept_id,
    cat_id,
    store_id,
    state_id,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales,
    round(avg(zero_freq), 4) AS zero_sales_frequency
FROM fact_sales
GROUP BY id, item_id, dept_id, cat_id, store_id, state_id
ORDER BY total_units_sold DESC;

-- 2. Category & Department Performance
CREATE OR REPLACE VIEW q4_category_performance AS
SELECT
    cat_id,
    dept_id,
    count(DISTINCT id) AS unique_item_stores,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales,
    round(avg(sell_price), 2) AS avg_sell_price
FROM fact_sales
GROUP BY cat_id, dept_id
ORDER BY total_estimated_revenue DESC;

-- 3. Item-level Aggregated Performance (across all stores)
CREATE OR REPLACE VIEW q4_item_global_performance AS
SELECT
    item_id,
    dept_id,
    cat_id,
    count(DISTINCT store_id) AS stores_selling,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_sales_per_store_day
FROM fact_sales
GROUP BY item_id, dept_id, cat_id
ORDER BY total_units_sold DESC;
