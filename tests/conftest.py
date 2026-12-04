"""Shared test fixtures."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alarm_api_simulator.app import create_app
from alarm_api_simulator.settings import Settings
from fastapi.testclient import TestClient

FIXED_NOW = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(sim_now=FIXED_NOW)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": "Bearer demo-token"}
