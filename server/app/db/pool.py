"""Postgres connection pool. Postgres is the source of truth."""

from psycopg_pool import ConnectionPool

from app.config import Settings


def create_pool(settings: Settings) -> ConnectionPool | None:
    """Return an unopened pool, or None if DATABASE_URL is not set."""
    url = settings.database_url.get_secret_value()
    if not url:
        return None
    return ConnectionPool(
        url,
        min_size=1,
        max_size=5,
        open=False,
        kwargs={"sslmode": "require", "connect_timeout": 5},
        # Hosted databases drop idle connections; test each one before use.
        check=ConnectionPool.check_connection,
    )


def ping(pool: ConnectionPool) -> None:
    with pool.connection(timeout=8) as conn:
        conn.execute("select 1")
