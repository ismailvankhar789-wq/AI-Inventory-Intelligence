-- ============================================================================
-- Stage 3: Analytical Views
-- AI-Powered Inventory & Demand Intelligence System
-- ============================================================================
-- Builds clean dimensional models and fact views over the verified chunks:
-- 1. dim_product : Unique item-store combinations with hierarchy (id, item_id, dept_id, cat_id, store_id, state_id)
-- 2. dim_calendar : Unique calendar days with temporal & event attributes
-- 3. dim_store : Unique stores and states
-- 4. fact_sales : Core transactional sales fact table with engineered features
-- 5. fact_prices : Weekly pricing analysis view
-- ============================================================================

-- 1. Product Dimension (Item-Store granularity)
CREATE OR REPLACE VIEW dim_product AS
SELECT DISTINCT
    id,
    item_id,
    dept_id,
    cat_id,
    store_id,
    state_id
FROM v_chunk_sales;

-- 2. Calendar Dimension (Daily granularity)
CREATE OR REPLACE VIEW dim_calendar AS
SELECT DISTINCT
    d,
    d_num,
    date,
    wm_yr_wk,
    weekday,
    wday,
    month,
    year,
    quarter,
    event_name_1,
    event_type_1,
    event_name_2,
    event_type_2,
    has_event,
    snap_CA,
    snap_TX,
    snap_WI,
    snap,
    is_weekend,
    is_month_start,
    is_month_end
FROM v_chunk_sales;

-- 3. Store Dimension (Store granularity)
CREATE OR REPLACE VIEW dim_store AS
SELECT DISTINCT
    store_id,
    state_id
FROM v_chunk_sales;

-- 4. Fact Sales (Transactional sales & features)
CREATE OR REPLACE VIEW fact_sales AS
SELECT
    id,
    item_id,
    dept_id,
    cat_id,
    store_id,
    state_id,
    d,
    d_num,
    date,
    wm_yr_wk,
    weekday,
    wday,
    month,
    year,
    quarter,
    sales,
    sell_price,
    event_name_1,
    event_type_1,
    event_name_2,
    event_type_2,
    snap_CA,
    snap_TX,
    snap_WI,
    has_event,
    snap,
    rolling_mean_7,
    rolling_mean_28,
    rolling_std_7,
    rolling_std_28,
    sales_growth,
    is_zero,
    zero_freq,
    sales_lag_1,
    sales_lag_7,
    sales_lag_28,
    price_change,
    price_pct_change,
    price_rolling_mean_4,
    price_rolling_std_4
FROM v_chunk_sales;

-- 5. Price Analysis View (Weekly price level per item-store)
CREATE OR REPLACE VIEW fact_prices AS
SELECT
    store_id,
    item_id,
    wm_yr_wk,
    sell_price,
    price_change,
    price_pct_change,
    price_rolling_mean_4,
    price_rolling_std_4
FROM v_chunk_sales
GROUP BY store_id, item_id, wm_yr_wk, sell_price, price_change, price_pct_change, price_rolling_mean_4, price_rolling_std_4;
