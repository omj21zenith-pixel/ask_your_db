"""seed.py and bootstrap_admin.py."""

from datetime import UTC, date, datetime

import pytest
from conftest import END_DATE

import seed
from bootstrap_admin import BootstrapError, bootstrap_admin


def snapshot(conn):
    tables = ("regions", "products", "customers", "orders", "order_items", "rls_demo")
    return {t: conn.execute(f"select * from business.{t} order by id").fetchall() for t in tables}


def test_seed_volumes_and_groups(connect, shop):
    conn = connect("migrator")
    counts = {table: len(rows) for table, rows in snapshot(conn).items() if table != "order_items"}
    assert counts == {
        "regions": 4,
        "products": 20,
        "customers": 100,
        "orders": 2000,
        "rls_demo": 12,
    }
    groups = conn.execute(
        "select g.name, array_agg(r.name order by r.name) from app.groups g"
        " join app.group_regions gr on gr.group_id = g.id"
        " join business.regions r on r.id = gr.region_id group by g.name"
    )
    assert dict(groups.fetchall()) == {
        "North": ["North"],
        "South": ["South"],
        "All Regions": ["East", "North", "South", "West"],
    }


def test_orders_span_eighteen_months(shop):
    dates = [o.ordered_at for o in shop.orders]
    assert min(dates) >= datetime(2025, 6, 1, tzinfo=UTC)
    assert max(dates) < datetime(2026, 12, 1, tzinfo=UTC)
    assert len({(d.year, d.month) for d in dates}) == 18


@pytest.mark.parametrize("end", [date(2027, 8, 31), date(2028, 2, 29), date(2027, 1, 1)])
def test_any_end_date_works(end):
    assert len(seed.generate(end).orders) == 2000


def test_seed_is_repeatable(connect, shop, users):
    conn = connect("migrator")
    before = snapshot(conn)
    members = conn.execute("select count(*) from app.user_groups").fetchone()

    assert seed.seed(conn, END_DATE) is False
    assert snapshot(conn) == before

    conn.execute("delete from business.orders where id <= 10")
    assert seed.seed(conn, END_DATE, reset=True) is True
    assert snapshot(conn) == before
    assert conn.execute("select count(*) from app.user_groups").fetchone() == members
    conn.rollback()


def test_bootstrap_creates_an_active_admin_and_can_rerun(connect, shop, make_auth_user):
    user_id, email = make_auth_user("owner")
    conn = connect("migrator")
    bootstrap_admin(conn, email.upper())
    conn.execute("update app.profiles set role = 'user', status = 'inactive'")
    bootstrap_admin(conn, email)
    row = conn.execute(
        "select p.role, p.status, array_agg(g.name) from app.profiles p"
        " join app.user_groups ug on ug.user_id = p.id join app.groups g on g.id = ug.group_id"
        " where p.id = %s group by p.role, p.status",
        (user_id,),
    ).fetchone()
    assert row == ("admin", "active", ["All Regions"])


def test_bootstrap_refuses_unknown_and_unconfirmed_users(connect, shop, make_auth_user):
    conn = connect("migrator")
    with pytest.raises(BootstrapError, match="No Auth user"):
        bootstrap_admin(conn, "nobody@example.com")
    with pytest.raises(BootstrapError, match="not confirmed"):
        bootstrap_admin(conn, make_auth_user("pending", confirmed=False)[1])
