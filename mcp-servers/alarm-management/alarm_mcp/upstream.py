"""Client for the Alarm Management API: bearer auth, timeouts, retries and an upstream record.

Retries apply only to timeouts, connection errors, 429 and 5xx. 4xx answers are final.
Every call produces an ``UpstreamRecord`` (never containing request headers or credentials)
that tools return in ``_meta.upstream`` for the raw request/response inspector.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Literal

import httpx2
from pydantic import BaseModel, SecretStr

ErrorKind = Literal["invalid", "auth", "not_found", "unavailable", "bad_response"]

BACKOFF_BASE_S = 0.5
RETRY_AFTER_CAP_S = 10.0
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
_KIND_FOR_STATUS: dict[int, ErrorKind] = {400: "invalid", 422: "invalid", 401: "auth",
                                          403: "auth", 404: "not_found"}  # fmt: skip

QueryValue = str | list[str]


class UpstreamRecord(BaseModel):
    method: str
    path: str
    query: dict[str, QueryValue]
    body: dict[str, Any] | None
    status: int | None
    duration_ms: float
    attempts: int
    response_headers: dict[str, str]


class UpstreamResponse(BaseModel):
    status: int
    body: Any
    record: UpstreamRecord


class UpstreamError(Exception):
    def __init__(
        self,
        kind: ErrorKind,
        status: int | None,
        attempts: int,
        detail: str,
        record: UpstreamRecord,
    ) -> None:
        super().__init__(detail)
        self.kind = kind
        self.status = status
        self.attempts = attempts
        self.detail = detail
        self.record = record


def _to_z(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)  # naive means UTC, as everywhere in this project
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _param(value: Any) -> str:
    if isinstance(value, datetime):
        return _to_z(value)
    if isinstance(value, list | tuple):
        return ",".join(_param(v) for v in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def encode_params(params: Mapping[str, Any] | None) -> dict[str, str]:
    """Drop None values; send lists as comma lists and datetimes as UTC ``...Z``."""
    return {k: _param(v) for k, v in (params or {}).items() if v is not None}


def _detail(response: httpx2.Response) -> str:
    """The API's error message, plus a short summary of validation errors when present."""
    try:
        error = response.json().get("error", {})
    except ValueError:
        return f"HTTP {response.status_code}"
    message = str(error.get("message") or f"HTTP {response.status_code}")
    errors = (error.get("details") or {}).get("errors") or []
    parts = []
    for e in errors[:5]:
        loc = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query"))
        parts.append(f"{loc}: {e.get('msg')}")
    return f"{message.rstrip('.')} ({'; '.join(parts)})" if parts else message


def _retry_after(response: httpx2.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


class AlarmApiClient:
    def __init__(
        self,
        base_url: str,
        token: SecretStr,
        timeout_s: float,
        max_attempts: int,
        http_client: httpx2.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._http = http_client or httpx2.AsyncClient(base_url=base_url)
        self._token = token
        self._timeout = timeout_s
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._rand = rand

    def _backoff(self, attempt: int) -> float:
        """Wait before attempt ``attempt + 1``: 0.5 s, 1 s, 2 s ... times jitter in [0.8, 1.2]."""
        jitter = 0.8 + 0.4 * float(self._rand())
        return float(BACKOFF_BASE_S * 2 ** (attempt - 1) * jitter)

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: Mapping[str, str],
    ) -> UpstreamResponse:
        query = encode_params(params)
        send_headers = {**headers, "Authorization": f"Bearer {self._token.get_secret_value()}"}
        started = time.perf_counter()
        status: int | None = None
        response_headers: dict[str, str] = {}
        last_error = "no attempt"

        def record(attempts: int) -> UpstreamRecord:
            return UpstreamRecord(
                method=method,
                path=path,
                query=dict(query),
                body=json,
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
                attempts=attempts,
                response_headers=response_headers,
            )

        for attempt in range(1, self._max_attempts + 1):
            wait = self._backoff(attempt)
            try:
                response = await self._http.request(
                    method, path, params=query, json=json, headers=send_headers,
                    timeout=self._timeout,
                )  # fmt: skip
            except httpx2.TimeoutException:
                status, response_headers, last_error = None, {}, "timeout"
            except httpx2.TransportError as exc:
                status, response_headers, last_error = None, {}, type(exc).__name__
            else:
                status = response.status_code
                response_headers = dict(response.headers)
                if status < 400:
                    try:
                        body = response.json()
                    except ValueError:
                        raise UpstreamError(
                            "bad_response", status, attempt, "response was not JSON",
                            record(attempt),
                        ) from None  # fmt: skip
                    return UpstreamResponse(status=status, body=body, record=record(attempt))
                if status not in RETRYABLE_STATUS:
                    kind = _KIND_FOR_STATUS.get(status, "invalid")
                    raise UpstreamError(kind, status, attempt, _detail(response), record(attempt))
                last_error = _detail(response)
                retry_after = _retry_after(response)
                if retry_after is not None:
                    wait = max(wait, min(retry_after, RETRY_AFTER_CAP_S))
            if attempt < self._max_attempts:
                await self._sleep(wait)
        attempts = self._max_attempts
        raise UpstreamError("unavailable", status, attempts, last_error, record(attempts))

    async def aclose(self) -> None:
        await self._http.aclose()
