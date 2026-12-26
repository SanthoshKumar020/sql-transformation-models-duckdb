# SQL Transformation Models in DuckDB (dbt-style layering, plain SQL)

**Personal / portfolio project** — Week 3 of building in public as a junior
data engineer. Synthetic data only; this is not production work and makes
no claim to be.

Raw e-commerce CSVs (customers, products, orders) are modelled into a
star schema using layered SQL transformation models — staging →
intermediate → marts — the same layering idea popularised by dbt,
implemented here in plain SQL files run against DuckDB. No dbt is used;
the point of the project is to understand *why* the layers exist before
reaching for the tool that automates them.

## Why

One giant SQL query that cleans, joins and aggregates at once is hard to
test and harder to debug: when a number is wrong, you don't know which
step broke it. Layering fixes that:

- **Staging** — one model per source table. Rename, cast, trim,
  de-duplicate. No joins, no business logic. If the source sends messy
  data (`'  chennai '`, `' Completed '`, duplicate orders, negative
  quantities), staging is the only place that knows.
- **Intermediate** — joins and derived measures that more than one mart
  needs (here: orders enriched with customer/product attributes and
  gross/net amounts), at the same grain as the source events.
- **Marts** — consumer-shaped tables: a star schema
  (`fct_orders` + `dim_customer` / `dim_product` / `dim_date`) plus two
  aggregate marts (`mart_daily_revenue`, `mart_customer_summary`).

## Architecture

```mermaid
flowchart LR
    subgraph raw["raw (as received, all VARCHAR)"]
        rc[raw_customers<br/>40 rows]
        rp[raw_products<br/>16 rows]
        ro[raw_orders<br/>513 rows incl. 13 dirty]
    end
    subgraph staging["staging (clean, typed, deduped)"]
        sc[stg_customers]
        sp[stg_products]
        so[stg_orders<br/>500 rows]
    end
    subgraph intermediate["intermediate"]
        io[int_orders_enriched<br/>500 rows]
    end
    subgraph marts["marts (star schema + aggregates)"]
        dc[dim_customer]
        dp[dim_product]
        dd[dim_date<br/>90 days]
        fo[fct_orders<br/>500 rows, 1 per order]
        mdr[mart_daily_revenue<br/>88 days]
        mcs[mart_customer_summary<br/>40 rows]
    end
    rc --> sc --> dc
    rp --> sp --> dp
    ro --> so --> io --> fo
    sc --> io
    sp --> io
    so --> dd
    fo --> mdr
    fo --> mcs
    dc --> mcs
```

## How to run

Requires Python 3.10+. No paid services, no API keys.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Build all models + run quality checks (uses data/sample/ by default)
python src/run_models.py

# Tests
python -m pytest -q

# Regenerate the synthetic sample data (deterministic, seed 42)
python src/generate_sample_data.py
```

The build is `CREATE OR REPLACE` throughout, so re-running it is safe
and produces identical row counts (CI proves this by building twice and
diffing the output).

## Output (actual run, 513-row synthetic sample, local DuckDB)

```
Row counts by model
  raw.raw_customers                                 40
  raw.raw_products                                  16
  raw.raw_orders                                   513
  staging.stg_customers                             40
  staging.stg_products                              16
  staging.stg_orders                               500
  intermediate.int_orders_enriched                 500
  marts.dim_customer                                40
  marts.dim_product                                 16
  marts.dim_date                                    90
  marts.fct_orders                                 500
  marts.mart_daily_revenue                          88
  marts.mart_customer_summary                       40

Quality checks (violations must be 0)
  [PASS] fct_orders order_id is unique: 0
  [PASS] fct_orders keys are not null: 0
  [PASS] every fct customer exists in dim_customer: 0
  [PASS] every fct product exists in dim_product: 0
  [PASS] every fct date exists in dim_date: 0
  [PASS] statuses are accepted values only: 0
  [PASS] quantities and amounts are positive: 0
  [PASS] daily revenue mart reconciles to fct completed orders: 0
```

The 13 dirty raw rows (5 duplicates, 3 unknown statuses, 2 negative
quantities, 2 missing customer keys, 1 unparseable date) are removed or
de-duplicated in `stg_orders`: 513 → 500. Of the 500 orders, 344 are
`completed`; only those count as revenue in the marts
(₹2,032,586.90 net on this synthetic sample).

Example question the star schema answers in one join — revenue by city:

```sql
SELECT c.city, round(sum(f.net_amount_inr), 2) AS net_revenue_inr
FROM marts.fct_orders f
JOIN marts.dim_customer c USING (customer_id)
WHERE f.status = 'completed'
GROUP BY c.city
ORDER BY net_revenue_inr DESC;
```

## Decisions

- **Plain SQL files + a 60-line Python runner, no framework.** The
  layering discipline (staging/intermediate/marts, one model per file,
  build order in `config/models.txt`) is the skill being practised; a
  framework would hide exactly the parts I wanted to learn.
- **Raw landed as all-VARCHAR.** Casting happens in staging with
  `TRY_CAST`, so one bad value (`order_date = 'not-a-date'`) becomes a
  filtered row instead of a failed load.
- **Grain declared per model.** `fct_orders` is one row per order,
  dims are one row per entity/day; tests assert uniqueness and that
  every fact key resolves in its dimension.
- **Status kept on the fact, revenue defined in the marts.** Cancelled /
  returned / pending orders stay visible; `mart_daily_revenue` counts
  `completed` only, and a reconciliation check proves the mart total
  equals the fact total.
- **DuckDB** because it runs the whole warehouse in one local file with
  real SQL (window functions, `FILTER`, `generate_series`) and zero
  setup cost.

## Limitations

- Full-refresh only: every run rebuilds every model. Fine at 500 rows;
  incremental models / watermarks are a later week.
- No slowly-changing dimensions: `dim_customer` holds current attributes
  only, so a customer who moves city rewrites history.
- Invalid rows are dropped in staging, not quarantined with reasons —
  the counts are visible (513 → 500) but the rejected rows aren't kept.
- Single currency, no tax/shipping, synthetic catalogue of 16 products.
- Build order is a hand-maintained list (`config/models.txt`), not a
  dependency graph — adding a model means editing the list.

## Bug fixed along the way

City normalisation first reached for `INITCAP()`, which DuckDB doesn't
have (learned the hard way in Week 2). `stg_customers` capitalises
explicitly — `upper(left(...)) || lower(substr(...))` — and a test
asserts no staging city has stray whitespace or lowercase initials, so
messy source values like `'  chennai '` can't leak into the dims again.

## Repo layout

```
config/models.txt        build order, one SQL file per model
data/sample/             synthetic raw CSVs (seed 42, incl. dirty rows)
docs/                    architecture + decisions notes
sql/staging/             stg_customers, stg_products, stg_orders
sql/intermediate/        int_orders_enriched
sql/marts/               dim_*, fct_orders, mart_*
src/run_models.py        loads raw, runs models, runs quality checks
src/generate_sample_data.py
tests/test_models.py     11 pytest tests on the sample data
.github/workflows/ci.yml ruff + pytest + build-twice smoke check
```

## Licence

MIT — see [LICENSE](LICENSE).
