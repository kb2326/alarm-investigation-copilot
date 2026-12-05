"""Simulator configuration, read from environment variables (see .env.example)."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .timeutil import UtcDatetime


def _env(name: str, env: str) -> AliasChoices:
    # Accept the field name in code and the documented env var name.
    return AliasChoices(name, env)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", populate_by_name=True, env_ignore_empty=True
    )

    api_token: str = Field("demo-token", validation_alias=_env("api_token", "ALARM_API_TOKEN"))
    # A naive SIM_NOW is read as UTC, like every other timestamp in the API.
    sim_now: UtcDatetime | None = Field(None, validation_alias=_env("sim_now", "SIM_NOW"))
    seed: int = Field(42, validation_alias=_env("seed", "SIM_SEED"))
    faults: str = Field("", validation_alias=_env("faults", "SIM_FAULTS"))
    slow_seconds: float = Field(15.0, validation_alias=_env("slow_seconds", "SIM_SLOW_SECONDS"))
    log_level: str = Field("INFO", validation_alias=_env("log_level", "LOG_LEVEL"))
    # Test-only probe routes; never set in deployment.
    debug_routes: bool = Field(False, validation_alias=_env("debug_routes", "SIM_DEBUG_ROUTES"))
