"""Generate deterministic synthetic sample data (seed 42).

Writes raw_customers.csv, raw_products.csv and raw_orders.csv into
data/sample/. The orders file deliberately contains dirty rows
(duplicates, invalid statuses, negative quantities, missing keys,
messy casing/whitespace) so the staging models have something to clean.
No real customer data is used anywhere.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"

CITIES = ["Chennai", "Bengaluru", "Hyderabad", "Coimbatore", "Madurai", "Pune"]
SEGMENTS = ["consumer", "consumer", "consumer", "small_business", "enterprise"]
CATEGORIES = ["electronics", "home", "fitness", "office"]
STATUSES = ["completed"] * 7 + ["pending", "cancelled", "returned"]


def build_customers(rng: random.Random, count: int = 40) -> list[dict]:
    rows = []
    for i in range(1, count + 1):
        city = rng.choice(CITIES)
        # A few rows arrive messy on purpose; staging must normalise them.
        if i % 9 == 0:
            city = f"  {city.lower()} "
        rows.append(
            {
                "customer_id": f"C{i:03d}",
                "customer_name": f"Customer {i:03d}",
                "city": city,
                "segment": rng.choice(SEGMENTS),
                "signup_date": (date(2025, 1, 1) + timedelta(days=rng.randrange(0, 330))).isoformat(),
            }
        )
    return rows


def build_products(rng: random.Random, count: int = 16) -> list[dict]:
    rows = []
    for i in range(1, count + 1):
        rows.append(
            {
                "product_id": f"P{i:03d}",
                "product_name": f"Product {i:03d}",
                "category": CATEGORIES[(i - 1) % len(CATEGORIES)],
                "list_price_inr": rng.choice([299, 499, 799, 1299, 1999, 3499, 5999]),
            }
        )
    return rows


def build_orders(
    rng: random.Random, customers: list[dict], products: list[dict], count: int = 500
) -> list[dict]:
    price_by_product = {p["product_id"]: p["list_price_inr"] for p in products}
    rows = []
    start = date(2026, 1, 1)
    for i in range(1, count + 1):
        product_id = rng.choice(products)["product_id"]
        order_date = start + timedelta(days=rng.randrange(0, 90))
        status = rng.choice(STATUSES)
        if i % 11 == 0:
            status = f" {status.title()} "
        rows.append(
            {
                "order_id": f"O{i:05d}",
                "customer_id": rng.choice(customers)["customer_id"],
                "product_id": product_id,
                "order_date": order_date.isoformat(),
                "status": status,
                "quantity": rng.randint(1, 5),
                "unit_price_inr": price_by_product[product_id],
                "discount_pct": rng.choice([0, 0, 0, 5, 10]),
                "updated_at": f"{order_date.isoformat()} 10:00:00",
            }
        )
    return rows


def add_dirty_rows(orders: list[dict]) -> list[dict]:
    """Append the kind of rows real source files contain."""
    dirty: list[dict] = []
    # 5 duplicates of existing orders with a later updated_at (latest wins).
    for original in orders[:5]:
        dup = dict(original)
        dup["quantity"] = int(original["quantity"]) + 1
        dup["updated_at"] = "2026-04-01 09:00:00"
        dirty.append(dup)
    base = dict(orders[10])
    for j, status in enumerate(["shipped-ish", "UNKNOWN", ""]):
        row = dict(base, order_id=f"OBAD{j}", status=status)
        dirty.append(row)
    for j in range(2):
        dirty.append(dict(base, order_id=f"ONEG{j}", quantity=-2))
    for j in range(2):
        dirty.append(dict(base, order_id=f"ONOC{j}", customer_id=""))
    dirty.append(dict(base, order_id="OBDATE", order_date="not-a-date"))
    return orders + dirty


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows -> {path}")


def main() -> None:
    rng = random.Random(SEED)
    customers = build_customers(rng)
    products = build_products(rng)
    orders = add_dirty_rows(build_orders(rng, customers, products))
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(SAMPLE_DIR / "raw_customers.csv", customers)
    write_csv(SAMPLE_DIR / "raw_products.csv", products)
    write_csv(SAMPLE_DIR / "raw_orders.csv", orders)


if __name__ == "__main__":
    main()
