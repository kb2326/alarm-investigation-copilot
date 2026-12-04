import pytest
from alarm_mcp.settings import Settings
from pydantic import ValidationError


def test_settings_require_server_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCP_SERVER_TOKEN", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_defaults_and_secret_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_SERVER_TOKEN", "abc")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.alarm_api_base_url == "http://localhost:8000"
    assert s.alarm_api_timeout_s == 10 and s.alarm_api_max_attempts == 3
    assert s.mcp_port == 9000 and s.mcp_host == "127.0.0.1"
    assert "abc" not in repr(s) and s.mcp_server_token.get_secret_value() == "abc"


def test_allowed_hosts_parse_comma_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_SERVER_TOKEN", "abc")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "localhost:*, mcp-server:* ,")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.mcp_allowed_hosts == ["localhost:*", "mcp-server:*"]
