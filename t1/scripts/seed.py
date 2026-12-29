"""Fill the database with synthetic shop data.

    python scripts/seed.py            # does nothing if the data already exists
    python scripts/seed.py --reset    # replaces ALL business data and restores group access

Needs DB_URL_MIGRATIONS in the environment. The same --end-date always gives the same data.
"""

import argparse
import os
import random
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import psycopg

RANDOM_SEED = 20_240_601
MONTHS = 18
CUSTOMER_COUNT = 100
ORDER_COUNT = 2_000

REGIONS = ["North", "South", "East", "West"]
GROUP_REGIONS = {"North": ["North"], "South": ["South"], "All Regions": REGIONS}

PRODUCTS = [
    ("Desk Lamp", "Home", "34.50"),
    ("Throw Blanket", "Home", "42.00"),
    ("Wall Clock", "Home", "27.95"),
    ("Storage Basket", "Home", "18.75"),
    ("Chef Knife", "Kitchen", "64.00"),
    ("Cutting Board", "Kitchen", "29.50"),
    ("Coffee Grinder", "Kitchen", "55.25"),
    ("Mixing Bowls", "Kitchen", "31.00"),
    ("Water Bottle", "Outdoor", "22.00"),
    ("Camping Chair", "Outdoor", "48.90"),
    ("Hiking Backpack", "Outdoor", "119.00"),
    ("Headlamp", "Outdoor", "26.40"),
    ("Wireless Mouse", "Electronics", "24.99"),
    ("Keyboard", "Electronics", "79.00"),
    ("USB-C Hub", "Electronics", "45.60"),
    ("Bluetooth Speaker", "Electronics", "89.95"),
    ("Notebook Set", "Stationery", "14.20"),
    ("Fountain Pen", "Stationery", "38.00"),
    ("Desk Organizer", "Stationery", "21.35"),
    ("Planner", "Stationery", "19.80"),
]
FIRST_NAMES = ["Avery", "Blake", "Casey", "Devon", "Emery", "Finley", "Harper", "Jordan"]
FIRST_NAMES += ["Kendall", "Morgan"]
LAST_NAMES = ["Abbott", "Barnes", "Chen", "Diaz", "Evans", "Fischer", "Gupta", "Hughes"]
LAST_NAMES += ["Ito", "Jensen"]


@dataclass(frozen=True)
class Item:
    product: int  # index into PRODUCTS
    quantity: int
    unit_price: Decimal


@dataclass(frozen=True)
class Order:
    customer: int  # index into ShopData.customers
    region: str
    status: str
    ordered_at: datetime
    items: tuple[Item, ...]


@dataclass(frozen=True)
class ShopData:
    customers: list[tuple[str, str]]  # (name, region)
    orders: list[Order]


def generate(end_date: date) -> ShopData:
    """Build the data set in memory. Orders fall in the 18 months before `end_date`."""
    rng = random.Random(RANDOM_SEED)  # noqa: S311 - synthetic data, not security
    end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=UTC)
    month_index = end.year * 12 + end.month - 1 - MONTHS
    start = end.replace(year=month_index // 12, month=month_index % 12 + 1, day=min(end.day, 28))
    span = int((end - start).total_seconds())

    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    rng.shuffle(names)
    customers = [(name, REGIONS[i % len(REGIONS)]) for i, name in enumerate(names[:CUSTOMER_COUNT])]

    orders = []
    for offset in sorted(rng.randrange(span) for _ in range(ORDER_COUNT)):
        customer = rng.randrange(CUSTOMER_COUNT)
        items = tuple(
            Item(product, rng.randint(1, 5), Decimal(PRODUCTS[product][2]))
            for product in rng.sample(range(len(PRODUCTS)), rng.randint(1, 4))
        )
        status = rng.choices(["completed", "refunded", "cancelled"], weights=[88, 7, 5])[0]
        ordered_at = start + timedelta(seconds=offset)
        orders.append(Order(customer, customers[customer][1], status, ordered_at, items))
    return ShopData(customers, orders)


def _copy(conn: psycopg.Connection, target: str, rows) -> None:
    with conn.cursor() as cur, cur.copy(f"copy {target} from stdin") as copy:
        for row in rows:
            copy.write_row(row)


def seed(conn: psycopg.Connection, end_date: date, reset: bool = False) -> bool:
    """Load the data in one transaction. Returns False if data exists and reset is off."""
    with conn.transaction():
        has_data = conn.execute(
            "select exists (select 1 from business.products)"
            " or exists (select 1 from business.customers)"
        ).fetchone()[0]
        if has_data and not reset:
            return False

        # Regions and groups are kept, so that users stay in their groups after a reset.
        conn.execute(
            "truncate business.order_items, business.orders, business.customers,"
            " business.products, business.rls_demo restart identity"
        )
        for region in REGIONS:
            conn.execute(
                "insert into business.regions (name) values (%s) on conflict do nothing", (region,)
            )
        region_ids = dict(conn.execute("select name, id from business.regions").fetchall())

        for group, regions in GROUP_REGIONS.items():
            conn.execute(
                "insert into app.groups (name) values (%s) on conflict do nothing", (group,)
            )
            conn.execute(
                "delete from app.group_regions"
                " where group_id = (select id from app.groups where name = %s)",
                (group,),
            )
            conn.execute(
                "insert into app.group_regions (group_id, region_id)"
                " select g.id, r.id from app.groups g, business.regions r"
                " where g.name = %s and r.name = any(%s)",
                (group, regions),
            )

        # Identities restart at 1 and COPY keeps row order, so list index + 1 is the row's ID.
        data = generate(end_date)
        _copy(conn, "business.products (name, category, unit_price)", PRODUCTS)
        _copy(
            conn,
            "business.customers (name, region_id)",
            ((name, region_ids[region]) for name, region in data.customers),
        )
        _copy(
            conn,
            "business.orders (customer_id, region_id, status, ordered_at)",
            ((o.customer + 1, region_ids[o.region], o.status, o.ordered_at) for o in data.orders),
        )
        _copy(
            conn,
            "business.order_items (order_id, product_id, quantity, unit_price)",
            (
                (order_id, item.product + 1, item.quantity, item.unit_price)
                for order_id, order in enumerate(data.orders, start=1)
                for item in order.items
            ),
        )
        _copy(
            conn,
            "business.rls_demo (region_id, note)",
            ((region_ids[r], f"Synthetic {r} note {n}") for r in REGIONS for n in (1, 2, 3)),
        )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Load synthetic shop data.")
    parser.add_argument(
        "--reset", action="store_true", help="replace all business data and restore group access"
    )
    parser.add_argument(
        "--end-date",
        type=date.fromisoformat,
        default=datetime.now(UTC).date(),
        help="orders end the day before this date, YYYY-MM-DD (default: today, UTC)",
    )
    args = parser.parse_args()
    url = os.environ.get("DB_URL_MIGRATIONS")
    if not url:
        print("Set DB_URL_MIGRATIONS in this terminal first.", file=sys.stderr)
        return 1
    with psycopg.connect(url) as conn:
        if not seed(conn, args.end_date, args.reset):
            print("Data already exists; nothing changed. Use --reset to replace it.")
            return 0
    print(f"Seeded {ORDER_COUNT} orders ending before {args.end_date}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
