"""Trace middleware: shared with the retrieval service, so it lives in ``obs.asgi``."""

from obs.asgi import TRACE_HEADERS, TraceMiddleware

__all__ = ["TRACE_HEADERS", "TraceMiddleware"]
