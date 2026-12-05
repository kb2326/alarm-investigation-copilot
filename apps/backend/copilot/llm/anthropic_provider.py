"""Claude through the official Anthropic SDK.

Practices from the SDK tool runner and the official guidance: adaptive thinking with an effort
level; tool_choice auto (Opus 5.5 rejects forced tool choice; the loop checks submit_answer was
called); prompt caching on the system prompt (the registry caches the tool definitions); the SDK
retries rate limits and 5xx itself; thinking blocks are sent back unchanged; a max_tokens or
refusal stop is reported as unusable so its tool calls never run.
"""

import time
from typing import Any

import anthropic
import httpx2

from ..settings import BackendSettings
from .base import LLMError, LLMTurn, ToolUse


class AnthropicProvider:
    def __init__(
        self,
        settings: BackendSettings,
        http_client: httpx2.AsyncClient | None = None,
        max_retries: int = 2,
    ) -> None:
        if settings.llm_api_key is None:
            raise LLMError(
                "LLM_API_KEY is not set; the anthropic provider needs it", retryable=False
            )
        self.name = f"anthropic:{settings.llm_model}"
        self._settings = settings
        self._client = anthropic.AsyncAnthropic(
            api_key=settings.llm_api_key.get_secret_value(),
            max_retries=max_retries,
            timeout=settings.llm_timeout_s,
            http_client=http_client,
        )

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn:
        s = self._settings
        started = time.perf_counter()
        params: dict[str, Any] = {
            "model": s.llm_model,
            "max_tokens": s.llm_max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": messages,
            "tools": tools,
            "tool_choice": {"type": "auto"},
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": s.llm_effort},
        }
        try:
            msg: anthropic.types.Message = await self._client.messages.create(**params)
        except anthropic.APIStatusError as exc:
            retryable = exc.status_code == 429 or exc.status_code >= 500
            reason = ""
            if exc.status_code == 400 and isinstance(exc.body, dict):
                # An invalid request is our bug; the API's reason (never a secret) says where.
                detail = exc.body.get("error", {})
                reason = (
                    f" ({str(detail.get('message', ''))[:300]})" if isinstance(detail, dict) else ""
                )
            raise LLMError(
                f"Claude API error {exc.status_code}: {type(exc).__name__}{reason}",
                retryable=retryable,
            ) from None
        except anthropic.APIConnectionError as exc:
            raise LLMError(
                f"Claude API unreachable: {type(exc).__name__}", retryable=True
            ) from None
        content = [block.model_dump(mode="json", exclude_none=True) for block in msg.content]
        uses = [ToolUse(b.id, b.name, dict(b.input)) for b in msg.content if b.type == "tool_use"]
        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        usage = msg.usage
        return LLMTurn(
            content=content,
            tool_uses=uses,
            text=text,
            stop_reason=msg.stop_reason,
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        )
