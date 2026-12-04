from alarm_mcp.trace import TraceContext


def test_meta_wins_over_headers() -> None:
    t = TraceContext.from_request(
        {"trace_id": "m-1", "client_id": "backend", "conversation_id": "c-7"},
        {"trace_id": "h-1", "x-client-id": "other"},
    )
    assert (t.trace_id, t.client_id, t.conversation_id) == ("m-1", "backend", "c-7")


def test_headers_used_when_meta_missing() -> None:
    t = TraceContext.from_request(None, {"trace_id": "h-1", "x-client-id": "gui"})
    assert (t.trace_id, t.client_id) == ("h-1", "gui")


def test_defaults_when_missing() -> None:
    t = TraceContext.from_request(None, None)
    assert len(t.trace_id) == 32 and t.client_id == "unknown" and t.conversation_id == "none"


def test_trace_id_is_sanitized_before_forwarding() -> None:
    for bad in ("abc\r\nX-Evil: 1", "has space", "x" * 129, "", 42):
        t = TraceContext.from_request({"trace_id": bad, "client_id": bad}, None)
        assert t.trace_id != bad and len(t.trace_id) == 32, bad
        assert t.client_id == "unknown"
    ok = TraceContext.from_request({"trace_id": "abc-1.2:3_X"}, None)
    assert ok.trace_id == "abc-1.2:3_X"


def test_metadata_tag_is_conversation_and_tool() -> None:
    t = TraceContext.from_request(
        {"trace_id": "t", "client_id": "b", "conversation_id": "c-1"}, None
    )
    assert t.upstream_headers("list_alarms") == {
        "trace_id": "t", "x-client-id": "b", "x-metadata-tag": "c-1:list_alarms"
    }  # fmt: skip
