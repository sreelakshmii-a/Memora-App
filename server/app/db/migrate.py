"""Applies migrations/*.sql in filename order, each exactly once."""

from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def apply_migrations(conn: psycopg.Connection) -> list[str]:
    """Return the names applied. Each file commits or rolls back as a whole."""
    with conn.transaction():
        conn.execute(
            "create table if not exists public.schema_migrations "
            "(name text primary key, applied_at timestamptz not null default now())"
        )
        conn.execute("alter table public.schema_migrations enable row level security")

    done = {row[0] for row in conn.execute("select name from public.schema_migrations")}
    applied = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute(
                "insert into public.schema_migrations (name) values (%s)", (path.name,)
            )
        applied.append(path.name)
    return applied
