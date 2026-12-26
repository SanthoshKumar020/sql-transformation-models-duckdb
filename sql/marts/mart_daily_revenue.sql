-- Aggregate mart: completed-order revenue per day.
CREATE OR REPLACE TABLE marts.mart_daily_revenue AS
SELECT
    order_date,
    count(*) AS completed_orders,
    sum(quantity) AS units_sold,
    round(sum(net_amount_inr), 2) AS net_revenue_inr
FROM marts.fct_orders
WHERE status = 'completed'
GROUP BY order_date
ORDER BY order_date;
