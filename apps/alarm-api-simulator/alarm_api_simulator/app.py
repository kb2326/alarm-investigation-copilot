"""Application factory."""

from fastapi import FastAPI
from obs import configure_logging

from .errors import install_error_handlers
from .faults import FaultPlan
from .middleware import TraceMiddleware
from .routes import assets, debug, health
from .settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging("alarm-api-simulator", settings.log_level)
    app = FastAPI(title="Alarm Management API Simulator", version="0.1.0")
    app.state.settings = settings
    app.state.faults = FaultPlan.parse(settings.faults)
    install_error_handlers(app)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    app.include_router(assets.router)
    if settings.debug_routes:
        app.include_router(debug.router)
    return app
