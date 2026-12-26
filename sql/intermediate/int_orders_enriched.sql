-- Intermediate: joins and derived measures that more than one mart
-- needs, kept out of staging (source-shaped) and out of the marts
-- (consumer-shaped). Grain stays one row per order.
CREATE OR REPLACE TABLE intermediate.int_orders_enriched AS
SELECT
    o.order_id,
    o.customer_id,
    c.customer_name,
    c.city AS customer_city,
    c.segment AS customer_segment,
    o.product_id,
    p.product_name,
    p.category AS product_category,
    o.order_date,
    o.status,
    o.quantity,
    o.unit_price_inr,
    o.discount_pct,
    round(o.quantity * o.unit_price_inr, 2) AS gross_amount_inr,
    round(o.quantity * o.unit_price_inr * (1 - o.discount_pct / 100), 2)
        AS net_amount_inr,
    (o.status = 'completed') AS is_revenue_order
FROM staging.stg_orders o
INNER JOIN staging.stg_customers c USING (customer_id)
INNER JOIN staging.stg_products p USING (product_id);
