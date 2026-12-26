# Architecture notes

Personal / portfolio project. SQL transformation models (dbt-style
layering) in plain SQL on DuckDB.

## Layers and grains

| Layer | Model | Grain | Job |
|---|---|---|---|
| raw | raw_customers / raw_products / raw_orders | as received | Land CSVs unchanged, all VARCHAR |
| staging | stg_customers / stg_products / stg_orders | one row per entity / order | Rename, cast (`TRY_CAST`), trim, normalise case, drop invalid rows, de-duplicate orders on `order_id` keeping latest `updated_at` |
| intermediate | int_orders_enriched | one row per order | Join customer/product attributes, derive gross/net amounts and `is_revenue_order` |
| marts | dim_customer / dim_product / dim_date | one row per entity / day | Descriptive attributes for slicing |
| marts | fct_orders | one row per order | Keys + additive measures; status retained |
| marts | mart_daily_revenue | one row per day | Completed-order revenue only |
| marts | mart_customer_summary | one row per customer | Completed orders + lifetime net revenue (sample window) |

## Rules the layering enforces

1. Nothing downstream reads `raw` except staging.
2. Staging never joins; intermediate never aggregates away the grain;
   marts never re-clean source mess.
3. Every model is `CREATE OR REPLACE`, so the full build is re-runnable
   and idempotent (verified in CI by building twice and diffing).
4. Quality checks (uniqueness, not-null, relationships to dims, accepted
   statuses, revenue reconciliation) run after the build and fail the
   process loudly — see `CHECKS` in `src/run_models.py`.

## What a framework would add

Dependency-graph ordering instead of `config/models.txt`, generated docs,
and built-in test declarations. Those are conveniences on top of this
structure, not replacements for understanding it — which is why this
project builds the structure by hand first.
