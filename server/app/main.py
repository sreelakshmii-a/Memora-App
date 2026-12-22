from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.db.pool import create_pool
from app.graph.driver import create_driver
from app.routers import health


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Open shared connections at startup and close them at shutdown. Neither
        # blocks, so the server still starts when a database is unreachable.
        app.state.settings = settings or Settings()
        app.state.pool = create_pool(app.state.settings)
        app.state.driver = create_driver(app.state.settings)
        if app.state.pool:
            app.state.pool.open(wait=False)
        try:
            yield
        finally:
            if app.state.pool:
                app.state.pool.close()
            if app.state.driver:
                app.state.driver.close()

    app = FastAPI(title="Memora API", lifespan=lifespan)
    app.include_router(health.router)
    return app


app = create_app()
