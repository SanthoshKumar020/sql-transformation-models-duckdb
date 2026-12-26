"""Tests for the SQL transformation models, run on the synthetic sample."""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from run_models import build


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    db_path = str(tmp_path_factory.mktemp("wh") / "test.duckdb")
    counts, checks = build(db_path, ROOT / "data" / "sample")
    con = duckdb.connect(db_path, read_only=True)
    yield con, counts, checks
    con.close()


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def test_raw_lands_as_received(warehouse):
    _, counts, _ = warehouse
    assert counts["raw.raw_customers"] == 40
    assert counts["raw.raw_products"] == 16
    assert counts["raw.raw_orders"] == 513  # includes 13 dirty rows


def test_staging_drops_dirty_rows(warehouse):
    con, counts, _ = warehouse
    # 513 raw - 5 duplicates - 3 bad status - 2 negative qty
    # - 2 missing customer - 1 bad date = 500
    assert counts["staging.stg_orders"] == 500
    assert scalar(con, "SELECT count(*) FROM staging.stg_orders WHERE quantity <= 0") == 0
    assert (
        scalar(
            con,
            "SELECT count(*) FROM staging.stg_orders "
            "WHERE status NOT IN ('completed','pending','cancelled','returned')",
        )
        == 0
    )


def test_staging_dedupe_keeps_latest_update(warehouse):
    con, _, _ = warehouse
    # O00001 appears twice; the later updated_at row has quantity 5.
    assert scalar(con, "SELECT quantity FROM staging.stg_orders WHERE order_id='O00001'") == 5
    assert scalar(con, "SELECT count(*) FROM staging.stg_orders WHERE order_id='O00001'") == 1


def test_staging_normalises_messy_text(warehouse):
    con, _, _ = warehouse
    cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM staging.stg_customers").fetchall()]
    assert all(c == c.strip() and c[0].isupper() for c in cities)
    statuses = [r[0] for r in con.execute("SELECT DISTINCT status FROM staging.stg_orders").fetchall()]
    assert set(statuses) <= {"completed", "pending", "cancelled", "returned"}


def test_fact_grain_is_one_row_per_order(warehouse):
    con, counts, _ = warehouse
    assert counts["marts.fct_orders"] == 500
    assert scalar(con, "SELECT count(DISTINCT order_id) FROM marts.fct_orders") == 500


def test_star_schema_keys_resolve(warehouse):
    con, _, _ = warehouse
    for dim, key in [
        ("dim_customer", "customer_id"),
        ("dim_product", "product_id"),
    ]:
        orphans = scalar(
            con,
            f"SELECT count(*) FROM marts.fct_orders f "
            f"LEFT JOIN marts.{dim} d USING ({key}) WHERE d.{key} IS NULL",
        )
        assert orphans == 0
    orphans = scalar(
        con,
        "SELECT count(*) FROM marts.fct_orders f "
        "LEFT JOIN marts.dim_date d ON d.date_day = f.order_date "
        "WHERE d.date_day IS NULL",
    )
    assert orphans == 0


def test_dim_date_covers_order_range(warehouse):
    con, counts, _ = warehouse
    assert counts["marts.dim_date"] == 90
    assert scalar(con, "SELECT min(date_day) FROM marts.dim_date") == scalar(
        con, "SELECT min(order_date) FROM marts.fct_orders"
    )
    assert scalar(con, "SELECT max(date_day) FROM marts.dim_date") == scalar(
        con, "SELECT max(order_date) FROM marts.fct_orders"
    )


def test_daily_revenue_counts_completed_only(warehouse):
    con, _, _ = warehouse
    completed = scalar(con, "SELECT count(*) FROM marts.fct_orders WHERE status='completed'")
    assert completed == 344
    assert scalar(con, "SELECT sum(completed_orders) FROM marts.mart_daily_revenue") == completed
    mart_total = scalar(con, "SELECT sum(net_revenue_inr) FROM marts.mart_daily_revenue")
    fact_total = scalar(
        con, "SELECT sum(net_amount_inr) FROM marts.fct_orders WHERE status='completed'"
    )
    assert abs(mart_total - fact_total) < 0.01


def test_customer_summary_covers_all_customers(warehouse):
    con, counts, _ = warehouse
    assert counts["marts.mart_customer_summary"] == counts["marts.dim_customer"] == 40
    assert (
        scalar(con, "SELECT sum(completed_orders) FROM marts.mart_customer_summary") == 344
    )


def test_all_quality_checks_pass(warehouse):
    _, _, checks = warehouse
    assert checks, "expected quality checks to run"
    assert all(violations == 0 for _, violations in checks)


def test_rebuild_is_idempotent(tmp_path):
    db_path = str(tmp_path / "rerun.duckdb")
    first_counts, _ = build(db_path, ROOT / "data" / "sample")
    second_counts, second_checks = build(db_path, ROOT / "data" / "sample")
    assert first_counts == second_counts
    assert all(violations == 0 for _, violations in second_checks)
