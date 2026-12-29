"""Three separate connection pools, one per database role.

Each pool opens on first use and loads only its own connection string.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from uuid import UUID

from psycopg import Connection
from psycopg.conninfo import conninfo_to_dict
from psycopg_pool import ConnectionPool

from askdb.config import AdminSettings, AppSettings, QuerySettings

MAX_POOL_SIZE = 3

_pools: dict[str, ConnectionPool] = {}
_lock = Lock()


def _get_pool(role: str, load_url) -> ConnectionPool:
    with _lock:
        if role not in _pools:
            url = load_url().get_secret_value()
            # The Supabase pooler expects "<role>.<project_ref>" as the username. Connecting as
            # the wrong role (the table owner above all) would silently bypass RLS.
            user = str(conninfo_to_dict(url).get("user", ""))
            if user.split(".")[0] != role:
                raise ValueError(f"The connection string for {role} must log in as {role}")
            _pools[role] = ConnectionPool(
                url,
                min_size=0,
                max_size=MAX_POOL_SIZE,
                timeout=10,
                check=ConnectionPool.check_connection,
                name=role,
                open=True,
            )
        return _pools[role]


def ai_reader_pool() -> ConnectionPool:
    return _get_pool("ai_reader", lambda: QuerySettings().db_url_ai_reader)


def app_server_pool() -> ConnectionPool:
    return _get_pool("app_server", lambda: AppSettings().db_url_app_server)


def admin_service_pool() -> ConnectionPool:
    return _get_pool("admin_service", lambda: AdminSettings().db_url_admin_service)


def close_pools() -> None:
    with _lock:
        for pool in _pools.values():
            pool.close()
        _pools.clear()


@contextmanager
def ai_reader_transaction(user_id: UUID) -> Iterator[Connection]:
    """Open a read-only transaction whose RLS identity is `user_id`.

    The identity is local to the transaction, so it cannot leak to the next user of the
    pooled connection. `user_id` must come from a server-verified token.
    """
    if not isinstance(user_id, UUID):
        raise TypeError("user_id must be a UUID")
    with ai_reader_pool().connection() as conn, conn.transaction():
        conn.execute("set transaction read only")
        conn.execute("select set_config('app.user_id', %s, true)", (str(user_id),))
        yield conn
