-- ============================================================================
-- Stage 3: Calendar & Event Analysis
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Queries:
-- 1. Weekday vs Weekend Sales Performance
-- 2. Event vs Non-Event Day Demand
-- 3. SNAP vs Non-SNAP Period Sales
-- ============================================================================

-- 1. Weekday vs Weekend Sales
CREATE OR REPLACE VIEW q8_weekday_vs_weekend AS
SELECT
    CASE WHEN wday IN (1, 2) THEN 'Weekend (Sat/Sun)' ELSE 'Weekday (Mon-Fri)' END AS day_type,
    weekday,
    wday,
    sum(sales) AS total_units_sold,
    round(sum(sales * sell_price), 2) AS total_estimated_revenue,
    round(avg(sales), 4) AS avg_daily_sales_per_item_store
FROM fact_sales
GROUP BY day_type, weekday, wday
ORDER BY wday;

-- 2. Event vs Non-Event Demand
CREATE OR REPLACE VIEW q8_event_vs_nonevent AS
SELECT
    CASE WHEN has_event = 1 THEN 'Event Day' ELSE 'Non-Event Day' END AS event_status,
    has_event,
    count(DISTINCT d) AS total_days,
    sum(sales) AS total_units_sold,
    round(avg(sales), 4) AS avg_sales_per_item_store_day
FROM fact_sales
GROUP BY event_status, has_event;

-- 3. SNAP Period Demand Analysis
CREATE OR REPLACE VIEW q8_snap_analysis AS
SELECT
    CASE WHEN snap = 1 THEN 'SNAP Active' ELSE 'SNAP Inactive' END AS snap_status,
    snap,
    sum(sales) AS total_units_sold,
    round(avg(sales), 4) AS avg_sales_per_item_store_day
FROM fact_sales
GROUP BY snap_status, snap;
