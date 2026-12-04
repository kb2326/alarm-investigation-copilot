"""Tool registration. Every tool is read-only, idempotent and limited to the Alarm API."""

from mcp import types

READ_ONLY = types.ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

ASSET_ID_PATTERN = r"^[A-Z]{1,5}-\d{3}$"
ALARM_ID_PATTERN = r"^ALM-\d{6}$"
TIME_HELP = "ISO-8601, e.g. 2026-09-05T08:00:00Z; a time without a zone is read as UTC"
