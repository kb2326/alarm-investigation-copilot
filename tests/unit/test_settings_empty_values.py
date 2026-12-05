"""`.env.example` documents empty values as "use the default" (e.g. `SIM_NOW=` = real clock,
`LLM_API_KEY=` = not configured). Every service must accept a .env copied from it unchanged."""

import pytest
from alarm_api_simulator.settings import Settings as SimSettings
from alarm_mcp.settings import Settings as McpSettings
from copilot.settings import BackendSettings

from rag.settings import RagSettings


def test_empty_sim_now_means_real_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIM_NOW", "")
    assert SimSettings(_env_file=None).sim_now is None  # type: ignore[call-arg]


def test_empty_llm_key_means_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "")
    assert BackendSettings(_env_file=None).llm_api_key is None  # type: ignore[call-arg]


@pytest.mark.parametrize("cls", [SimSettings, McpSettings, RagSettings, BackendSettings])
def test_every_service_ignores_empty_env_values(cls: type) -> None:
    assert cls.model_config.get("env_ignore_empty") is True
