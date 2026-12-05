"""MCP server configuration, read from environment variables (see .env.example)."""

from typing import Annotated, Any

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _env(name: str, env: str) -> AliasChoices:
    # Accept the field name in code and the documented env var name.
    return AliasChoices(name, env)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", populate_by_name=True, env_ignore_empty=True
    )

    alarm_api_base_url: str = Field(
        "http://localhost:8000", validation_alias=_env("alarm_api_base_url", "ALARM_API_BASE_URL")
    )
    alarm_api_token: SecretStr = Field(
        SecretStr("demo-token"), validation_alias=_env("alarm_api_token", "ALARM_API_TOKEN")
    )
    alarm_api_timeout_s: float = Field(
        10.0, gt=0, validation_alias=_env("alarm_api_timeout_s", "ALARM_API_TIMEOUT_S")
    )
    alarm_api_max_attempts: int = Field(
        3, ge=1, le=5, validation_alias=_env("alarm_api_max_attempts", "ALARM_API_MAX_ATTEMPTS")
    )
    # Required: callers (the backend) must present this bearer token. No default on purpose.
    mcp_server_token: SecretStr = Field(
        validation_alias=_env("mcp_server_token", "MCP_SERVER_TOKEN"), min_length=1
    )
    mcp_host: str = Field("127.0.0.1", validation_alias=_env("mcp_host", "MCP_HOST"))
    mcp_port: int = Field(9000, validation_alias=_env("mcp_port", "MCP_PORT"))
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        ["localhost:*", "127.0.0.1:*"],
        validation_alias=_env("mcp_allowed_hosts", "MCP_ALLOWED_HOSTS"),
    )
    log_level: str = Field("INFO", validation_alias=_env("log_level", "LOG_LEVEL"))

    @field_validator("mcp_allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, v: Any) -> Any:
        if isinstance(v, str):
            return [h.strip() for h in v.split(",") if h.strip()]
        return v
