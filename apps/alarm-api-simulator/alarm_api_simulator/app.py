"""Application factory."""

from datetime import UTC, datetime

from fastapi import FastAPI
from obs import configure_logging

from .data.catalog import ASSETS
from .data.generator import generate_alarms
from .data.store import AlarmStore
from .errors import install_error_handlers
from .faults import FaultPlan
from .middleware import TraceMiddleware
from .routes import alarms, analysis, assets, debug, health, platform
from .settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging("alarm-api-simulator", settings.log_level)
    app = FastAPI(title="Alarm Management API Simulator", version="0.1.0")
    app.state.settings = settings
    app.state.faults = FaultPlan.parse(settings.faults)
    app.state.calculations = {}
    now = settings.sim_now or datetime.now(UTC)
    app.state.now = now
    app.state.store = AlarmStore(generate_alarms(now, settings.seed), ASSETS)
    install_error_handlers(app)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    app.include_router(assets.router)
    app.include_router(analysis.router)
    app.include_router(alarms.router)
    app.include_router(platform.router)
    if settings.debug_routes:
        app.include_router(debug.router)
    return app
