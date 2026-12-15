-- ============================================================================
-- Stage 3: Pricing Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Average selling price by category and department
-- 2. Price change frequency and magnitude
-- 3. Price comparison across stores for top items
-- ============================================================================

-- 1. Average Selling Price by Category
CREATE OR REPLACE VIEW q7_price_by_category AS
SELECT
    cat_id,
    dept_id,
    count(*) AS price_records,
    round(min(sell_price), 2) AS min_price,
    round(max(sell_price), 2) AS max_price,
    round(avg(sell_price), 2) AS avg_sell_price,
    round(quantile_cont(sell_price, 0.5), 2) AS median_sell_price
FROM fact_sales
WHERE sell_price IS NOT NULL
GROUP BY cat_id, dept_id
ORDER BY avg_sell_price DESC;

-- 2. Price Volatility & Changes
CREATE OR REPLACE VIEW q7_price_volatility AS
SELECT
    id,
    item_id,
    store_id,
    count(DISTINCT sell_price) AS unique_price_points,
    round(min(sell_price), 2) AS min_price,
    round(max(sell_price), 2) AS max_price,
    round(avg(sell_price), 2) AS avg_sell_price,
    sum(CASE WHEN price_change != 0 THEN 1 ELSE 0 END) AS total_price_changes
FROM fact_sales
GROUP BY id, item_id, store_id
ORDER BY total_price_changes DESC;
