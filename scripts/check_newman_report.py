"""Fail the contract run on any newman failure, HTTP error or request error.

Most requests in the supplied Postman collections have no test scripts, so a 4xx/5xx
response would otherwise pass silently. Usage:

    python scripts/check_newman_report.py var/newman/*.json
"""

import json
import sys
from pathlib import Path
from typing import Any


def check(report: dict[str, Any]) -> list[str]:
    name = report.get("collection", {}).get("info", {}).get("name", "?")
    run = report.get("run", {})
    msgs = []
    for f in run.get("failures", []):
        source = f.get("source", {}).get("name", "?")
        msgs.append(f"{name} :: {source} :: {f.get('error', {}).get('message', 'failure')}")
    for ex in run.get("executions", []):
        item = ex.get("item", {}).get("name", "?")
        if ex.get("requestError"):
            msgs.append(f"{name} :: {item} :: {ex['requestError'].get('message', 'request error')}")
        code = ex.get("response", {}).get("code")
        if isinstance(code, int) and code >= 400:
            msgs.append(f"{name} :: {item} :: HTTP {code}")
    return msgs


def main(argv: list[str]) -> int:
    failures: list[str] = []
    requests = 0
    for path in argv:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        requests += len(report.get("run", {}).get("executions", []))
        failures += check(report)
    for msg in failures:
        print(msg)
    if failures:
        print(
            f"contract FAILED: {len(argv)} reports, {requests} requests, {len(failures)} failures"
        )
        return 1
    print(f"contract OK: {len(argv)} reports, {requests} requests, 0 failures")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
