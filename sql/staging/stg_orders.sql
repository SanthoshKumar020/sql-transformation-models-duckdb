-- Staging orders: cast safely, drop rows that cannot be trusted
-- (missing keys, unknown status, non-positive quantity, bad date),
-- then de-duplicate on order_id keeping the latest updated_at.
CREATE OR REPLACE TABLE staging.stg_orders AS
WITH cleaned AS (
    SELECT
        trim(order_id) AS order_id,
        nullif(trim(customer_id), '') AS customer_id,
        nullif(trim(product_id), '') AS product_id,
        TRY_CAST(order_date AS DATE) AS order_date,
        lower(trim(status)) AS status,
        TRY_CAST(quantity AS INTEGER) AS quantity,
        TRY_CAST(unit_price_inr AS DECIMAL(12, 2)) AS unit_price_inr,
        TRY_CAST(discount_pct AS DECIMAL(5, 2)) AS discount_pct,
        TRY_CAST(updated_at AS TIMESTAMP) AS updated_at
    FROM raw.raw_orders
),
valid AS (
    SELECT *
    FROM cleaned
    WHERE order_id IS NOT NULL
      AND customer_id IS NOT NULL
      AND product_id IS NOT NULL
      AND order_date IS NOT NULL
      AND status IN ('completed', 'pending', 'cancelled', 'returned')
      AND quantity > 0
      AND unit_price_inr >= 0
      AND discount_pct BETWEEN 0 AND 100
),
deduped AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY order_id ORDER BY updated_at DESC
        ) AS rn
    FROM valid
)
SELECT
    order_id, customer_id, product_id, order_date, status,
    quantity, unit_price_inr, discount_pct, updated_at
FROM deduped
WHERE rn = 1;
