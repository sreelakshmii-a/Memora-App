import re

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.db import pool as db
from app.db.migrate import MIGRATIONS_DIR
from app.graph import driver as graph
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    # Never touch the real databases, even if server/.env is filled in.
    for name in ("DATABASE_URL", "NEO4J_URI"):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(Settings(_env_file=None))) as c:
        yield c


def test_server_runs_without_databases(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "backend": "ok",
        "postgres": "not configured",
        "graph": "not configured",
    }


def test_all_ok(client, monkeypatch):
    client.app.state.pool = client.app.state.driver = FakeConnection()
    monkeypatch.setattr(db, "ping", lambda pool: None)
    monkeypatch.setattr(graph, "ping", lambda driver, database: None)
    assert client.get("/health").json() == {"backend": "ok", "postgres": "ok", "graph": "ok"}


def test_one_failure_is_isolated_and_leaks_nothing(client, monkeypatch, caplog):
    def fail(pool):
        raise RuntimeError("password=hunter2")

    client.app.state.pool = client.app.state.driver = FakeConnection()
    monkeypatch.setattr(db, "ping", fail)
    monkeypatch.setattr(graph, "ping", lambda driver, database: None)
    response = client.get("/health")
    assert response.json() == {"backend": "ok", "postgres": "error", "graph": "ok"}
    assert "hunter2" not in response.text + caplog.text


def test_unencrypted_neo4j_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, neo4j_uri="bolt://localhost:7687")


def test_every_table_enables_rls():
    sql = "\n".join(p.read_text(encoding="utf-8") for p in MIGRATIONS_DIR.glob("*.sql"))
    tables = set(re.findall(r"create table (\S+)", sql))
    protected = set(re.findall(r"alter table (\S+) enable row level security", sql))
    assert tables and tables == protected


class FakeConnection:
    def close(self):
        pass
