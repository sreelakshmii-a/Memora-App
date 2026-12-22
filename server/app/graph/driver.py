"""Neo4j driver. The graph is a derived index and can always be rebuilt."""

from neo4j import Driver, GraphDatabase

from app.config import Settings
from app.graph import queries


def create_driver(settings: Settings) -> Driver | None:
    """Return a driver (it connects on first use), or None if not configured."""
    if not settings.neo4j_uri:
        return None
    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
        connection_timeout=5,
        connection_acquisition_timeout=8,
        max_transaction_retry_time=5,
    )


def ping(driver: Driver, database: str) -> None:
    driver.execute_query(queries.PING, database_=database or None)


def apply_schema(driver: Driver, database: str) -> None:
    for statement in queries.SCHEMA:
        driver.execute_query(statement, database_=database or None)
