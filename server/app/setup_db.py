"""Prepare both databases. Safe to re-run.

    python -m app.setup_db
"""

import sys

import psycopg

from app.config import Settings
from app.db.migrate import apply_migrations
from app.graph.driver import apply_schema, create_driver


def main() -> int:
    settings = Settings()
    ok = True

    url = settings.database_url.get_secret_value()
    if url:
        try:
            with psycopg.connect(
                url, sslmode="require", connect_timeout=10, autocommit=True
            ) as conn:
                applied = apply_migrations(conn)
            print("postgres OK:", ", ".join(applied) or "already up to date")
        except psycopg.Error as exc:
            ok = False
            print(f"postgres FAILED: {type(exc).__name__}: {exc}")
    else:
        ok = False
        print("postgres SKIPPED: DATABASE_URL is empty in server/.env")

    driver = create_driver(settings)
    if driver:
        with driver:
            try:
                apply_schema(driver, settings.neo4j_database)
                print("graph OK: constraints and index in place")
            except Exception as exc:  # report any failure; this is a CLI
                ok = False
                print(f"graph FAILED: {type(exc).__name__}: {exc}")
    else:
        ok = False
        print("graph SKIPPED: NEO4J_URI is empty in server/.env")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
