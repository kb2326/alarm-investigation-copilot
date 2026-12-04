"""Bearer-token check used by every endpoint except /health."""

import secrets

from fastapi import Request

from .errors import ApiError


def require_bearer(request: Request) -> None:
    expected: str = request.app.state.settings.api_token
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    # Compare bytes: compare_digest raises TypeError on non-ASCII str, which would be a 500.
    if scheme.lower() != "bearer" or not secrets.compare_digest(
        token.encode("utf-8"), expected.encode("utf-8")
    ):
        raise ApiError(401, "unauthorized", "Missing or invalid bearer token")
