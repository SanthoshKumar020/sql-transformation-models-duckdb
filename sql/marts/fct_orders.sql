-- Fact: one row per order (the grain). Keys point at the dims;
-- measures are additive amounts. Status is kept so consumers decide
-- what counts as revenue -- the daily mart uses completed only.
CREATE OR REPLACE TABLE marts.fct_orders AS
SELECT
    order_id,
    customer_id,
    product_id,
    order_date,
    status,
    quantity,
    unit_price_inr,
    discount_pct,
    gross_amount_inr,
    net_amount_inr,
    is_revenue_order
FROM intermediate.int_orders_enriched;
