"""Trace context for one tool call: where it came from, and the headers forwarded upstream.

Values arrive from the caller (MCP request ``_meta`` first, then HTTP headers). They are client
input, not identity, so only short, safe tokens are forwarded; anything else is replaced.
"""

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_SAFE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _clean(value: Any) -> str | None:
    return value if isinstance(value, str) and _SAFE.match(value) else None


@dataclass(frozen=True)
class TraceContext:
    trace_id: str
    client_id: str
    conversation_id: str

    @classmethod
    def from_request(
        cls, meta: Mapping[str, Any] | None, headers: Mapping[str, str] | None
    ) -> "TraceContext":
        meta = meta or {}
        headers = headers or {}
        return cls(
            trace_id=_clean(meta.get("trace_id"))
            or _clean(headers.get("trace_id"))
            or uuid.uuid4().hex,
            client_id=_clean(meta.get("client_id"))
            or _clean(headers.get("x-client-id"))
            or "unknown",
            conversation_id=_clean(meta.get("conversation_id")) or "none",
        )

    def upstream_headers(self, tool: str) -> dict[str, str]:
        """The literal trace headers the Alarm API expects."""
        return {
            "trace_id": self.trace_id,
            "x-client-id": self.client_id,
            "x-metadata-tag": f"{self.conversation_id}:{tool}",
        }
