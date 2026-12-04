"""Application factory."""

from fastapi import FastAPI
from obs import configure_logging

from .routes import health
from .settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging("alarm-api-simulator", settings.log_level)
    app = FastAPI(title="Alarm Management API Simulator", version="0.1.0")
    app.state.settings = settings
    app.include_router(health.router)
    return app
