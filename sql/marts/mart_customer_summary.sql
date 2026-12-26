-- Aggregate mart: lifetime (sample-window) summary per customer,
-- including customers with zero completed orders.
CREATE OR REPLACE TABLE marts.mart_customer_summary AS
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    c.segment,
    count(f.order_id) FILTER (WHERE f.status = 'completed')
        AS completed_orders,
    coalesce(
        round(sum(f.net_amount_inr) FILTER (WHERE f.status = 'completed'), 2),
        0
    ) AS lifetime_net_revenue_inr,
    max(f.order_date) FILTER (WHERE f.status = 'completed')
        AS last_completed_order_date
FROM marts.dim_customer c
LEFT JOIN marts.fct_orders f USING (customer_id)
GROUP BY c.customer_id, c.customer_name, c.city, c.segment
ORDER BY lifetime_net_revenue_inr DESC;
