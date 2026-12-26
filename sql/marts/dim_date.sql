-- Dimension: one row per calendar day covering the order range,
-- so analysts join on date_day instead of extracting parts everywhere.
CREATE OR REPLACE TABLE marts.dim_date AS
WITH bounds AS (
    SELECT min(order_date) AS start_day, max(order_date) AS end_day
    FROM staging.stg_orders
)
SELECT
    CAST(day AS DATE) AS date_day,
    CAST(extract(year FROM day) AS INTEGER) AS year,
    CAST(extract(month FROM day) AS INTEGER) AS month,
    CAST(extract(day FROM day) AS INTEGER) AS day_of_month,
    dayname(CAST(day AS DATE)) AS day_name,
    (extract(dow FROM day) IN (0, 6)) AS is_weekend
FROM bounds, generate_series(start_day, end_day, INTERVAL 1 DAY) AS t(day);
