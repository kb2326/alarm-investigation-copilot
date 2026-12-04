import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_newman_report.py"
spec = importlib.util.spec_from_file_location("check_newman_report", SCRIPT)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules["check_newman_report"] = mod
spec.loader.exec_module(mod)


def _report(executions: list[dict[str, Any]], failures: list[dict[str, Any]] | None = None) -> Any:
    return {
        "collection": {"info": {"name": "Alarm-API-Simulator"}},
        "run": {"executions": executions, "failures": failures or []},
    }


def _exec(name: str, code: int) -> dict[str, Any]:
    return {"item": {"name": name}, "response": {"code": code}}


def test_clean_report_has_no_failures() -> None:
    assert mod.check(_report([_exec("01 - Health", 200), _exec("02 - Assets", 200)])) == []


def test_http_error_names_the_request() -> None:
    msgs = mod.check(_report([_exec("01 - Health", 200), _exec("04 - Get Alarm", 404)]))
    assert msgs == ["Alarm-API-Simulator :: 04 - Get Alarm :: HTTP 404"]


def test_assertion_failure_is_reported() -> None:
    failure = {"source": {"name": "05 - Summary"}, "error": {"message": "expected 200"}}
    msgs = mod.check(_report([_exec("05 - Summary", 200)], [failure]))
    assert msgs == ["Alarm-API-Simulator :: 05 - Summary :: expected 200"]


def test_request_error_is_reported() -> None:
    ex = {"item": {"name": "06 - Trends"}, "requestError": {"message": "ECONNREFUSED"}}
    assert mod.check(_report([ex])) == ["Alarm-API-Simulator :: 06 - Trends :: ECONNREFUSED"]


def test_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(_report([_exec("a", 200)])))
    bad.write_text(json.dumps(_report([_exec("b", 500)])))
    assert mod.main([str(good)]) == 0
    assert "contract OK: 1 reports, 1 requests, 0 failures" in capsys.readouterr().out
    assert mod.main([str(good), str(bad)]) == 1
    assert "b :: HTTP 500" in capsys.readouterr().out
