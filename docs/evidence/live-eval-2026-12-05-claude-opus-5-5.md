# Live eval: 2026-12-05

- Model: `claude-opus-5-5`
- Passed: 1 of 1
- Distinct tool paths: 1 (CLI-12 needs at least 3)
- Estimated cost: $0.4130

Scored on structure, not wording (see `apps/backend/copilot/eval.py`).

| Case | Result | Status | Tool path | Tokens in / out | Cost | Time | Failures |
|---|---|---|---|---|---|---|---|
| acceptance | PASS | complete | search_assets → summarize_alarms → get_asset_metadata → list_alarms → correlate_alarms → get_operator_recommendations → search_procedures | 109699 / 8151 | $0.4130 | 63.8s | - |
