"""Each database role can do its own job and nothing else."""

import re
from uuid import uuid4

import pytest
from conftest import APP_ROLES, MIGRATIONS
from psycopg import errors, sql

APP_TABLES = [
    "profiles",
    "groups",
    "user_groups",
    "chats",
    "messages",
    "glossary",
    "audit_log",
    "agent_steps",
    "group_regions",
]
BUSINESS_TABLES = ["regions", "products", "customers", "orders", "order_items", "rls_demo"]
WRITES = ("INSERT", "UPDATE", "DELETE", "TRUNCATE")


def test_table_lists_are_complete_and_rls_is_on(connect, urls):
    rows = connect("superuser").execute(
        "select relnamespace::regnamespace::text, relname, relrowsecurity from pg_class"
        " where relkind in ('r', 'p') and relnamespace::regnamespace::text in ('app', 'business')"
    )
    found = {(schema, table): rls for schema, table, rls in rows}
    listed = {("app", t) for t in APP_TABLES} | {("business", t) for t in BUSINESS_TABLES}
    assert set(found) == listed
    assert all(found.values())


@pytest.mark.parametrize("role", APP_ROLES)
def test_roles_have_no_special_powers(connect, role):
    row = connect("superuser").execute(
        "select rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles"
        " where rolname = %s",
        (role,),
    )
    assert row.fetchone() == (False, False, False, False)


def test_migrations_contain_no_passwords():
    for path in MIGRATIONS.glob("*.sql"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bpassword\s+(null|')", text, re.IGNORECASE), path.name


@pytest.mark.parametrize("table", BUSINESS_TABLES)
def test_ai_reader_cannot_write_business(connect, table):
    conn = connect("ai_reader")
    with pytest.raises(errors.ReadOnlySqlTransaction):
        conn.execute(f"delete from business.{table}")
    conn.rollback()
    # Turning the read-only default off must not help: the privilege itself is missing.
    conn.execute("set transaction read write")
    with pytest.raises(errors.InsufficientPrivilege):
        conn.execute(f"delete from business.{table}")
    conn.rollback()
    for privilege in WRITES:
        query = "select has_table_privilege(%s, %s)"
        assert conn.execute(query, (f"business.{table}", privilege)).fetchone() == (False,)


@pytest.mark.parametrize("table", APP_TABLES)
def test_ai_reader_cannot_read_app(connect, table):
    with pytest.raises(errors.InsufficientPrivilege):
        connect("ai_reader").execute(f"select 1 from app.{table}")


@pytest.mark.parametrize("table", BUSINESS_TABLES)
def test_app_server_cannot_read_business(connect, table):
    with pytest.raises(errors.InsufficientPrivilege):
        connect("app_server").execute(f"select 1 from business.{table}")


@pytest.mark.parametrize("role", APP_ROLES)
@pytest.mark.parametrize("table", ["audit_log", "agent_steps"])
@pytest.mark.parametrize(
    "statement", ["update {} set error = 'x'", "delete from {}", "truncate {}"]
)
def test_audit_records_are_append_only(connect, role, table, statement):
    conn = connect(role)
    conn.execute("set transaction read write")
    query = sql.SQL(statement).format(sql.Identifier("app", table))
    with pytest.raises(errors.InsufficientPrivilege):
        conn.execute(query)


def test_app_server_can_record_a_run(connect, users):
    conn, run_id = connect("app_server"), uuid4()
    conn.execute(
        "insert into app.audit_log (run_id, actor_id, action, status)"
        " values (%s, %s, 'question', 'success')",
        (run_id, users["north"]),
    )
    conn.execute(
        "insert into app.agent_steps (run_id, step_no, kind, status, started_at)"
        " values (%s, 1, 'model_call', 'success', now())",
        (run_id,),
    )
    query = "select count(*) from app.agent_steps where run_id = %s"
    assert conn.execute(query, (run_id,)).fetchone() == (1,)


def test_app_server_cannot_change_roles_or_delete_chats(connect):
    for statement in ("update app.profiles set role = 'admin'", "delete from app.chats"):
        conn = connect("app_server")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(statement)


@pytest.mark.parametrize("role", ["ai_reader", "app_server"])
@pytest.mark.parametrize("call", ["authz.set_demo_rls(false)", "authz.health_snapshot()"])
def test_admin_functions_are_admin_only(connect, role, call):
    with pytest.raises(errors.InsufficientPrivilege):
        connect(role).execute(f"select {call}")


def test_admin_service_can_use_admin_functions(connect):
    conn = connect("admin_service")
    snapshot = conn.execute("select authz.health_snapshot()").fetchone()[0]
    assert snapshot["connections"] >= 1
    assert snapshot["database_bytes"] > 0
    conn.execute("select authz.set_demo_rls(false)")
    off = conn.execute(
        "select relname from pg_class where not relrowsecurity and relkind = 'r'"
        " and relnamespace in ('app'::regnamespace, 'business'::regnamespace)"
    )
    assert off.fetchall() == [("rls_demo",)]
    conn.rollback()


def test_ai_reader_has_a_statement_timeout(connect):
    assert connect("ai_reader").execute("show statement_timeout").fetchone() == ("10s",)
