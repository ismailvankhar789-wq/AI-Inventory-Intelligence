-- ============================================================================
-- Stage 3: Demand Behaviour & Intermittent Sales Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Zero-sales frequency and intermittency distribution
-- 2. Demand variability (mean and standard deviation)
-- 3. High-demand vs low-demand products
-- ============================================================================

-- 1. Item-Store Demand Behaviour Summary
CREATE OR REPLACE VIEW q6_demand_behaviour AS
SELECT
    id,
    item_id,
    dept_id,
    cat_id,
    store_id,
    state_id,
    sum(sales) AS total_units_sold,
    round(avg(sales), 4) AS mean_daily_sales,
    round(stddev(sales), 4) AS std_daily_sales,
    round(avg(zero_freq), 4) AS zero_sales_frequency,
    sum(is_zero) AS total_zero_days,
    count(*) AS total_days,
    CASE
        WHEN avg(zero_freq) > 0.8 THEN 'Highly Intermittent (Zero-Heavy)'
        WHEN avg(zero_freq) > 0.4 THEN 'Moderately Intermittent'
        ELSE 'Regular Demand'
    END AS demand_pattern_type
FROM fact_sales
GROUP BY id, item_id, dept_id, cat_id, store_id, state_id;

-- 2. Demand Pattern Summary Aggregation
CREATE OR REPLACE VIEW q6_demand_pattern_summary AS
SELECT
    demand_pattern_type,
    count(DISTINCT id) AS unique_item_stores,
    sum(total_units_sold) AS total_units_sold,
    round(avg(mean_daily_sales), 4) AS avg_daily_sales
FROM q6_demand_behaviour
GROUP BY demand_pattern_type
ORDER BY unique_item_stores DESC;
