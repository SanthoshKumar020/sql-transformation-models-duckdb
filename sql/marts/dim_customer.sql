-- Dimension: one row per customer (grain = customer_id).
CREATE OR REPLACE TABLE marts.dim_customer AS
SELECT customer_id, customer_name, city, segment, signup_date
FROM staging.stg_customers;
