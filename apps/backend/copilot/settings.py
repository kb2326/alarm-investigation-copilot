"""Backend configuration, read from environment variables (see .env.example)."""

from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _env(name: str, env: str) -> AliasChoices:
    return AliasChoices(name, env)


class BackendSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", populate_by_name=True, env_ignore_empty=True
    )

    llm_provider: Literal["anthropic", "scripted"] = Field(
        "anthropic", validation_alias=_env("llm_provider", "LLM_PROVIDER")
    )
    llm_api_key: SecretStr | None = Field(None, validation_alias=_env("llm_api_key", "LLM_API_KEY"))
    llm_model: str = Field("claude-opus-5-5", validation_alias=_env("llm_model", "LLM_MODEL"))
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = Field(
        "medium", validation_alias=_env("llm_effort", "LLM_EFFORT")
    )
    llm_timeout_s: float = Field(60.0, validation_alias=_env("llm_timeout_s", "LLM_TIMEOUT_S"))
    llm_max_tokens: int = Field(16000, validation_alias=_env("llm_max_tokens", "LLM_MAX_TOKENS"))
    mcp_server_url: str = Field(
        "http://localhost:9000/mcp", validation_alias=_env("mcp_server_url", "MCP_SERVER_URL")
    )
    mcp_server_token: SecretStr = Field(
        SecretStr("change-me-local-mcp-token"),
        validation_alias=_env("mcp_server_token", "MCP_SERVER_TOKEN"),
    )
    retrieval_url: str = Field(
        "http://localhost:8100", validation_alias=_env("retrieval_url", "RETRIEVAL_URL")
    )
    host: str = Field("127.0.0.1", validation_alias=_env("host", "BACKEND_HOST"))
    port: int = Field(8080, validation_alias=_env("port", "BACKEND_PORT"))
    cors_origins: Annotated[list[str], NoDecode] = Field(
        ["http://localhost:3000"], validation_alias=_env("cors_origins", "CORS_ORIGINS")
    )
    agent_max_turns: int = Field(
        12, ge=1, validation_alias=_env("agent_max_turns", "AGENT_MAX_TURNS")
    )
    agent_max_tool_calls: int = Field(
        30, ge=1, validation_alias=_env("agent_max_tool_calls", "AGENT_MAX_TOOL_CALLS")
    )
    agent_deadline_s: float = Field(
        150.0, gt=0, validation_alias=_env("agent_deadline_s", "AGENT_DEADLINE_S")
    )
    log_level: str = Field("INFO", validation_alias=_env("log_level", "LOG_LEVEL"))

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split(cls, v: Any) -> Any:
        return [o.strip() for o in v.split(",") if o.strip()] if isinstance(v, str) else v
