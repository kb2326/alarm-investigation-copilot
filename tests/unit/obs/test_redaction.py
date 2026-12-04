from obs import redact


def test_redacts_secret_keys_case_insensitive() -> None:
    out = redact({"Authorization": "Bearer x", "api_key": "k", "trace_id": "t"})
    assert out == {"Authorization": "[REDACTED]", "api_key": "[REDACTED]", "trace_id": "t"}
