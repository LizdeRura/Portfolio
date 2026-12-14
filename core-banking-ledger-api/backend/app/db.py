from contextlib import contextmanager
from typing import Iterator, Optional

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

_pool: Optional[ConnectionPool] = None


def init_pool(conninfo: Optional[str] = None) -> ConnectionPool:
    global _pool
    if _pool is not None:
        return _pool
    dsn = conninfo or settings.database_url
    _pool = ConnectionPool(
        conninfo=dsn,
        min_size=2,
        max_size=25,
        kwargs={"row_factory": dict_row},
        open=True,
    )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_connection() -> Iterator:
    pool = init_pool()
    with pool.connection() as conn:
        yield conn
