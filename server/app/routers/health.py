import asyncio
import logging
from collections.abc import Callable

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.db import pool as db
from app.graph import driver as graph

router = APIRouter()
log = logging.getLogger("uvicorn.error")


class Health(BaseModel):
    backend: str
    postgres: str
    graph: str


async def _check(name: str, ping: Callable[[], None] | None) -> str:
    if ping is None:
        return "not configured"
    try:
        # The drivers are synchronous, so run them off the event loop.
        await asyncio.to_thread(ping)
        return "ok"
    except Exception as exc:
        # Public endpoint: expose no detail. Log the type only, as driver
        # messages can contain hostnames and usernames.
        log.warning("health: %s failed: %s", name, type(exc).__name__)
        return "error"


@router.get("/health")
async def health(request: Request) -> Health:
    """Always 200 if the server is up; each field reports one dependency."""
    state = request.app.state
    postgres, graph_status = await asyncio.gather(
        _check("postgres", state.pool and (lambda: db.ping(state.pool))),
        _check("graph", state.driver and (lambda: graph.ping(state.driver, state.settings.neo4j_database))),
    )
    return Health(backend="ok", postgres=postgres, graph=graph_status)
