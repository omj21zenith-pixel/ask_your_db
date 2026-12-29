"""The application's own pools, against the real database."""

from uuid import uuid4

import pytest
from psycopg import errors

from askdb import db

COUNT = "select count(*) from business.orders"


def test_each_pool_logs_in_as_its_own_role(pools):
    found = []
    for pool in (db.ai_reader_pool(), db.app_server_pool(), db.admin_service_pool()):
        assert pool.max_size == 3
        with pool.connection() as conn:
            found.append(conn.execute("select current_user").fetchone()[0])
    assert found == ["ai_reader", "app_server", "admin_service"]


def test_identity_does_not_survive_connection_reuse(pools, users):
    # Hold every other slot so that the pool must hand back the same connection.
    pool = db.ai_reader_pool()
    held = [pool.getconn() for _ in range(db.MAX_POOL_SIZE - 1)]
    try:
        with db.ai_reader_transaction(users["north"]) as conn:
            first_pid = conn.info.backend_pid
            north = conn.execute(COUNT).fetchone()[0]
        with pool.connection() as conn:
            assert conn.info.backend_pid == first_pid
            assert conn.execute(COUNT).fetchone() == (0,)
        with db.ai_reader_transaction(users["south"]) as conn:
            assert conn.info.backend_pid == first_pid
            south = conn.execute(COUNT).fetchone()[0]
    finally:
        for conn in held:
            pool.putconn(conn)
    assert north > 0
    assert south > 0
    assert north != south


def test_identity_is_cleared_after_a_failed_query(pools, users):
    pool = db.ai_reader_pool()
    with pytest.raises(errors.UndefinedTable), db.ai_reader_transaction(users["north"]) as conn:
        pid = conn.info.backend_pid
        conn.execute("select * from business.missing")
    with pool.connection() as conn:
        assert conn.info.backend_pid == pid
        assert conn.execute(COUNT).fetchone() == (0,)


def test_user_id_must_be_a_uuid(pools):
    with pytest.raises(TypeError), db.ai_reader_transaction(str(uuid4())):
        pass


def test_wrong_role_is_refused(pools, monkeypatch):
    monkeypatch.setenv("DB_URL_AI_READER", "postgresql://postgres.ref:hunter2@localhost/postgres")
    with pytest.raises(ValueError, match="must log in as ai_reader") as caught:
        db.ai_reader_pool()
    assert "hunter2" not in str(caught.value)
