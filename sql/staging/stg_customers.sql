-- Staging: one model per source table. Rename/cast/trim only --
-- no joins, no business logic. Downstream models never touch raw.
CREATE OR REPLACE TABLE staging.stg_customers AS
SELECT
    trim(customer_id) AS customer_id,
    trim(customer_name) AS customer_name,
    -- Normalise messy city values like '  chennai ' -> 'Chennai'.
    -- DuckDB has no INITCAP, so capitalise explicitly.
    upper(left(trim(city), 1)) || lower(substr(trim(city), 2)) AS city,
    lower(trim(segment)) AS segment,
    CAST(signup_date AS DATE) AS signup_date
FROM raw.raw_customers
WHERE nullif(trim(customer_id), '') IS NOT NULL;
