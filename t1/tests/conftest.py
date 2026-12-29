"""A real Postgres for every test run.

By default a throwaway server starts from bundled binaries (TEST_PG_VERSION: 16 or 18).
CI sets TEST_DATABASE_URL instead: a superuser URL for an empty, disposable local server.
"""

import os
import secrets
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

import seed
from askdb import db

MIGRATIONS = Path(__file__).parents[1] / "supabase" / "migrations"
APP_ROLES = ("ai_reader", "app_server", "admin_service")
END_DATE = date(2026, 12, 1)


@pytest.fixture(scope="session")
def superuser_url(tmp_path_factory):
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        if conninfo_to_dict(url).get("host") not in ("localhost", "127.0.0.1"):
            pytest.exit("TEST_DATABASE_URL must point at a disposable local server", 2)
        yield url
        return
    import pixeltable_pgserver

    version = int(os.environ.get("TEST_PG_VERSION", "16"))
    with pixeltable_pgserver.get_server(
        tmp_path_factory.mktemp("pg"), cleanup_mode="delete", postgres_version=version
    ) as server:
        yield server.get_uri()


@pytest.fixture(scope="session")
def urls(superuser_url):
    """Connection strings by role, for a migrated database.

    The migration runs as a non-superuser that owns the database, because the hosted Supabase
    `postgres` role is not a superuser either.
    """
    passwords = {role: secrets.token_urlsafe(16) for role in ("migrator", *APP_ROLES)}
    with psycopg.connect(superuser_url, autocommit=True) as conn:
        conn.execute(f"create role migrator login createrole password '{passwords['migrator']}'")
        conn.execute("grant pg_monitor to migrator")
        conn.execute("create database askdb_test owner migrator")

    result = {"superuser": make_conninfo(superuser_url, dbname="askdb_test")}
    for role, password in passwords.items():
        result[role] = make_conninfo(result["superuser"], user=role, password=password)

    with psycopg.connect(result["superuser"]) as conn:
        # Stand-in for the parts of Supabase Auth that this project reads.
        conn.execute("""
            create schema auth;
            create table auth.users (
              id uuid primary key, email text,
              email_confirmed_at timestamptz, deleted_at timestamptz
            );
            grant usage on schema auth to migrator;
            grant select, references on auth.users to migrator;
        """)
    with psycopg.connect(result["migrator"]) as conn:
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
        for role in APP_ROLES:
            conn.execute(f"alter role {role} with login password '{passwords[role]}'")
    return result


@pytest.fixture(scope="session")
def shop(urls):
    """The seeded data as Python objects: a source of truth that never touches SQL."""
    with psycopg.connect(urls["migrator"]) as conn:
        assert seed.seed(conn, END_DATE)
    return seed.generate(END_DATE)


@pytest.fixture
def connect(urls):
    """Open connections by role name; all are rolled back and closed after the test."""
    opened = []

    def _connect(role: str) -> psycopg.Connection:
        conn = psycopg.connect(urls[role])
        opened.append(conn)
        return conn

    yield _connect
    for conn in opened:
        conn.close()


@pytest.fixture(scope="session")
def make_auth_user(urls):
    def _make(name: str, confirmed: bool = True) -> tuple[UUID, str]:
        user_id, email = uuid4(), f"{name}-{uuid4().hex[:8]}@example.com"
        with psycopg.connect(urls["superuser"]) as conn:
            conn.execute(
                "insert into auth.users (id, email, email_confirmed_at) values (%s, %s, %s)",
                (user_id, email, datetime.now(UTC) if confirmed else None),
            )
        return user_id, email

    return _make


@pytest.fixture(scope="session")
def users(urls, shop, make_auth_user):
    """User IDs by name."""
    specs = {
        "north": ("active", ["North"]),
        "south": ("active", ["South"]),
        "everywhere": ("active", ["All Regions"]),
        "north_and_south": ("active", ["North", "South"]),
        "no_groups": ("active", []),
        "inactive": ("inactive", ["All Regions"]),
        "deleted": ("deleted", ["All Regions"]),
    }
    ids = {}
    with psycopg.connect(urls["migrator"]) as conn:
        for name, (status, groups) in specs.items():
            ids[name], email = make_auth_user(name)
            conn.execute(
                "insert into app.profiles (id, email, display_name, status)"
                " values (%s, %s, %s, %s)",
                (ids[name], email, name, status),
            )
            conn.execute(
                "insert into app.user_groups (user_id, group_id)"
                " select %s, id from app.groups where name = any(%s)",
                (ids[name], groups),
            )
    return ids


@pytest.fixture
def pools(urls, monkeypatch):
    """Point the application's own pools at the test database."""
    for role in APP_ROLES:
        monkeypatch.setenv(f"DB_URL_{role.upper()}", urls[role])
    monkeypatch.setenv("SUPABASE_URL", "http://localhost")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    db.close_pools()
    yield
    db.close_pools()
