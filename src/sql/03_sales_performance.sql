-- ============================================================================
-- Stage 3: Sales Performance Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Overall summary (Total units sold, total revenue, average daily sales, active days)
-- 2. Daily sales trend
-- 3. Weekly sales trend
-- 4. Monthly and yearly comparisons
-- ============================================================================

-- 1. Overall Sales Summary
CREATE OR REPLACE VIEW q3_overall_summary AS
SELECT
    count(*) AS total_record_rows,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales_per_item_store,
    min(date) AS start_date,
    max(date) AS end_date,
    count(DISTINCT date) AS total_days,
    count(DISTINCT id) AS unique_item_stores
FROM fact_sales;

-- 2. Daily Sales Trend
CREATE OR REPLACE VIEW q3_daily_sales_trend AS
SELECT
    date,
    d,
    sum(sales) AS daily_units_sold,
    round(sum(sales * sell_price), 2) AS daily_estimated_revenue,
    count(DISTINCT id) AS active_items_stores
FROM fact_sales
GROUP BY date, d
ORDER BY date;

-- 3. Weekly Sales Trend
CREATE OR REPLACE VIEW q3_weekly_sales_trend AS
SELECT
    wm_yr_wk,
    min(date) AS week_start_date,
    max(date) AS week_end_date,
    sum(sales) AS weekly_units_sold,
    round(sum(sales * sell_price), 2) AS weekly_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales
FROM fact_sales
GROUP BY wm_yr_wk
ORDER BY wm_yr_wk;

-- 4. Monthly Sales Summary
CREATE OR REPLACE VIEW q3_monthly_sales AS
SELECT
    year,
    month,
    sum(sales) AS monthly_units_sold,
    round(sum(sales * sell_price), 2) AS monthly_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales
FROM fact_sales
GROUP BY year, month
ORDER BY year, month;
