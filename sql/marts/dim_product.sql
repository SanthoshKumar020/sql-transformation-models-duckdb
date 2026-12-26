-- Dimension: one row per product (grain = product_id).
CREATE OR REPLACE TABLE marts.dim_product AS
SELECT product_id, product_name, category, list_price_inr
FROM staging.stg_products;
