"""Pick the LLM provider from configuration (CLI-13): one setting, one class per vendor."""

from ..settings import BackendSettings
from .anthropic_provider import AnthropicProvider
from .base import LLMProvider


def make_provider(settings: BackendSettings) -> LLMProvider | None:
    """None when no provider can run (no API key, or the scripted provider without a script)."""
    if settings.llm_provider == "anthropic" and settings.llm_api_key is not None:
        return AnthropicProvider(settings)
    return None
