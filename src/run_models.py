"""Run the SQL transformation models in order against DuckDB.

Layers (dbt-style layering, plain SQL -- no dbt involved):
  raw          CSVs landed exactly as received (all VARCHAR)
  staging      one model per source: rename, cast, trim, de-duplicate
  intermediate joins/enrichment that more than one mart needs
  marts        star schema (fct_orders + dims) and aggregate marts

Every model is CREATE OR REPLACE, so re-running the whole build is safe
and produces identical row counts. Quality checks run at the end and the
process exits non-zero if any check fails.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW_TABLES = {
    "raw_customers": "raw_customers.csv",
    "raw_products": "raw_products.csv",
    "raw_orders": "raw_orders.csv",
}
SCHEMAS = ["raw", "staging", "intermediate", "marts"]


def load_raw(con: duckdb.DuckDBPyConnection, data_dir: Path) -> dict[str, int]:
    counts = {}
    for table, filename in RAW_TABLES.items():
        path = (data_dir / filename).as_posix()
        con.execute(
            f"CREATE OR REPLACE TABLE raw.{table} AS "
            f"SELECT * FROM read_csv_auto('{path}', header=true, all_varchar=true)"
        )
        counts[f"raw.{table}"] = con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]
    return counts


def run_models(con: duckdb.DuckDBPyConnection, config_path: Path) -> dict[str, int]:
    counts = {}
    for line in config_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sql_path = ROOT / line
        con.execute(sql_path.read_text(encoding="utf-8"))
        # Model name convention: sql/<layer>/<model>.sql -> <layer>.<model>
        model = f"{sql_path.parent.name}.{sql_path.stem}"
        counts[model] = con.execute(f"SELECT count(*) FROM {model}").fetchone()[0]
    return counts


CHECKS: dict[str, str] = {
    "fct_orders order_id is unique": """
        SELECT count(*) FROM (
            SELECT order_id FROM marts.fct_orders GROUP BY 1 HAVING count(*) > 1
        )""",
    "fct_orders keys are not null": """
        SELECT count(*) FROM marts.fct_orders
        WHERE order_id IS NULL OR customer_id IS NULL OR product_id IS NULL
           OR order_date IS NULL""",
    "every fct customer exists in dim_customer": """
        SELECT count(*) FROM marts.fct_orders f
        LEFT JOIN marts.dim_customer d USING (customer_id)
        WHERE d.customer_id IS NULL""",
    "every fct product exists in dim_product": """
        SELECT count(*) FROM marts.fct_orders f
        LEFT JOIN marts.dim_product d USING (product_id)
        WHERE d.product_id IS NULL""",
    "every fct date exists in dim_date": """
        SELECT count(*) FROM marts.fct_orders f
        LEFT JOIN marts.dim_date d ON d.date_day = f.order_date
        WHERE d.date_day IS NULL""",
    "statuses are accepted values only": """
        SELECT count(*) FROM marts.fct_orders
        WHERE status NOT IN ('completed', 'pending', 'cancelled', 'returned')""",
    "quantities and amounts are positive": """
        SELECT count(*) FROM marts.fct_orders
        WHERE quantity <= 0 OR gross_amount_inr < 0 OR net_amount_inr < 0""",
    "daily revenue mart reconciles to fct completed orders": """
        SELECT CASE WHEN abs(
            (SELECT coalesce(sum(net_revenue_inr), 0) FROM marts.mart_daily_revenue)
            - (SELECT coalesce(sum(net_amount_inr), 0) FROM marts.fct_orders
               WHERE status = 'completed')
        ) < 0.01 THEN 0 ELSE 1 END""",
}


def run_checks(con: duckdb.DuckDBPyConnection) -> list[tuple[str, int]]:
    return [(name, con.execute(sql).fetchone()[0]) for name, sql in CHECKS.items()]


def build(db_path: str, data_dir: Path) -> tuple[dict[str, int], list[tuple[str, int]]]:
    con = duckdb.connect(db_path)
    try:
        for schema in SCHEMAS:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        counts = load_raw(con, data_dir)
        counts.update(run_models(con, ROOT / "config" / "models.txt"))
        checks = run_checks(con)
        return counts, checks
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(ROOT / "warehouse.duckdb"))
    parser.add_argument("--data-dir", default=str(ROOT / "data" / "sample"))
    args = parser.parse_args(argv)

    counts, checks = build(args.db, Path(args.data_dir))
    print("Row counts by model")
    for model, count in counts.items():
        print(f"  {model:<45} {count:>6}")
    print("\nQuality checks (violations must be 0)")
    failed = 0
    for name, violations in checks:
        status = "PASS" if violations == 0 else "FAIL"
        failed += violations != 0
        print(f"  [{status}] {name}: {violations}")
    if failed:
        print(f"\n{failed} check(s) failed", file=sys.stderr)
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
