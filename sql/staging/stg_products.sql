CREATE OR REPLACE TABLE staging.stg_products AS
SELECT
    trim(product_id) AS product_id,
    trim(product_name) AS product_name,
    lower(trim(category)) AS category,
    CAST(list_price_inr AS DECIMAL(12, 2)) AS list_price_inr
FROM raw.raw_products
WHERE nullif(trim(product_id), '') IS NOT NULL;
