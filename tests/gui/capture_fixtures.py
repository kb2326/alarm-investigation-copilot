"""Capture the event streams the frontend unit tests replay (GUI-09).

Run `uv run python -m tests.gui.capture_fixtures` after any change to the contracts or the
scenarios. A test in tests/unit/backend fails when the committed files are stale. run_id,
trace_id, conversation_id, ts and the timings (duration_ms, latency_ms) differ on every run,
so the staleness test ignores them.
"""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.gui.server import build_app

FIXTURE_DIR = (
    Path(__file__).resolve().parents[2] / "apps" / "frontend" / "src" / "test" / "fixtures"
)
HAPPY_Q = "Investigate alarm ALM-000101: Discharge Pressure Low on BFP-101"


def _post(c: TestClient, conv: str, text: str, alarm_id: str | None = None) -> list[dict[str, Any]]:
    body: dict[str, Any] = {"text": text}
    if alarm_id:
        body["alarm_id"] = alarm_id
    r = c.post(f"/api/conversations/{conv}/messages", json=body)
    r.raise_for_status()
    events = []
    for block in r.text.strip().split("\n\n"):
        data = next(line[6:] for line in block.splitlines() if line.startswith("data: "))
        events.append(json.loads(data))
    return events


def capture(log_level: str = "INFO") -> dict[str, list[dict[str, Any]]]:
    with TestClient(build_app(log_level=log_level)) as c:
        conv = str(c.post("/api/conversations").json()["conversation_id"])
        happy = _post(c, conv, HAPPY_Q, "ALM-000101")
        follow = _post(c, conv, "follow up: which procedure?")
        fresh = str(c.post("/api/conversations").json()["conversation_id"])
        error = _post(c, fresh, "show tool error")
    return {"happy": happy, "follow-up": follow, "tool-error": error}


def main() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for name, events in capture("WARNING").items():
        text = json.dumps(events, indent=2, ensure_ascii=False) + "\n"
        (FIXTURE_DIR / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {name}.json ({len(events)} events)")


if __name__ == "__main__":
    main()
