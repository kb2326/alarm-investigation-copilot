"""Real services for the live eval. The simulator runs on today's clock, because real Claude
computes "the last 90 days" from today's date."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alarm_mcp.settings import Settings

from tests.e2e.conftest import retrieval_url  # noqa: F401  (re-exported fixture)
from tests.integration.mcp.conftest import e2e_stack


@pytest.fixture(scope="module")
def live_stack() -> Iterator[tuple[str, Settings]]:
    yield from e2e_stack(sim_now=datetime.now(UTC).replace(microsecond=0))
