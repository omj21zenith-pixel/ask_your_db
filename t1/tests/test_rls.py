"""Each user sees exactly the rows their groups allow."""

from decimal import Decimal
from uuid import uuid4

import pytest

REVENUE = """
    select count(distinct o.id), coalesce(sum(i.quantity * i.unit_price), 0)
    from business.orders o join business.order_items i on i.order_id = o.id
    where o.status = 'completed'
"""
REGIONAL_TABLES = ("regions", "customers", "orders", "order_items", "rls_demo")


def as_user(conn, user_id):
    conn.execute("select set_config('app.user_id', %s, true)", (str(user_id),))
    return conn


def expected(shop, regions):
    orders = [o for o in shop.orders if o.region in regions and o.status == "completed"]
    return len(orders), sum((i.quantity * i.unit_price for o in orders for i in o.items), Decimal())


@pytest.mark.parametrize(
    ("user", "regions"),
    [
        ("north", {"North"}),
        ("south", {"South"}),
        ("north_and_south", {"North", "South"}),
        ("everywhere", {"North", "South", "East", "West"}),
    ],
)
def test_totals_match_trusted_calculation(connect, users, shop, user, regions):
    conn = as_user(connect("ai_reader"), users[user])
    assert conn.execute(REVENUE).fetchone() == expected(shop, regions)


def test_north_and_south_totals_differ(connect, users):
    north = as_user(connect("ai_reader"), users["north"]).execute(REVENUE).fetchone()
    south = as_user(connect("ai_reader"), users["south"]).execute(REVENUE).fetchone()
    assert north[1] > 0
    assert south[1] > 0
    assert north != south


def test_every_regional_table_is_filtered(connect, users, shop):
    conn = as_user(connect("ai_reader"), users["north"])
    assert conn.execute("select name from business.regions").fetchall() == [("North",)]
    north_id = conn.execute("select id from business.regions").fetchone()[0]
    for table in ("customers", "orders", "rls_demo"):
        found = conn.execute(f"select distinct region_id from business.{table}").fetchall()
        assert found == [(north_id,)], table
    items = conn.execute("select count(*) from business.order_items").fetchone()[0]
    assert items == sum(len(o.items) for o in shop.orders if o.region == "North")


@pytest.mark.parametrize("user", ["no_groups", "inactive", "deleted", "unknown"])
def test_users_without_access_see_no_rows(connect, users, user):
    conn = as_user(connect("ai_reader"), users.get(user) or uuid4())
    for table in REGIONAL_TABLES:
        assert conn.execute(f"select count(*) from business.{table}").fetchone() == (0,), table


@pytest.mark.parametrize("value", [None, ""])
def test_missing_user_id_sees_no_rows(connect, users, value):
    conn = connect("ai_reader")
    if value is not None:
        as_user(conn, value)
    for table in (*REGIONAL_TABLES, "products"):
        assert conn.execute(f"select count(*) from business.{table}").fetchone() == (0,), table


@pytest.mark.parametrize(("user", "count"), [("north", 20), ("no_groups", 20), ("inactive", 0)])
def test_products_need_only_an_active_user(connect, users, user, count):
    conn = as_user(connect("ai_reader"), users[user])
    assert conn.execute("select count(*) from business.products").fetchone() == (count,)


def test_revoking_a_region_applies_to_the_next_query(connect, users):
    # Everything runs in one rolled-back transaction, so other tests are unaffected.
    conn = connect("superuser")
    as_user(conn, users["north"])
    conn.execute("set local role ai_reader")
    assert conn.execute("select count(*) from business.orders").fetchone()[0] > 0
    conn.execute("reset role")
    conn.execute("delete from app.user_groups where user_id = %s", (users["north"],))
    conn.execute("set local role ai_reader")
    assert conn.execute("select count(*) from business.orders").fetchone() == (0,)
