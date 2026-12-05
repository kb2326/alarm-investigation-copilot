# Live eval: 2026-12-05

- Model: `claude-sonnet-5-5`
- Passed: 7 of 7
- Distinct tool paths: 5 (CLI-12 needs at least 3)
- Estimated cost: $0.4032

Scored on structure, not wording (see `apps/backend/copilot/eval.py`).

| Case | Result | Status | Tool path | Tokens in / out | Cost | Time | Failures |
|---|---|---|---|---|---|---|---|
| acceptance | PASS | complete | search_assets → summarize_alarms → list_alarms → correlate_alarms → get_asset_metadata → search_procedures → get_operator_recommendations | 62362 / 4054 | $0.0871 | 27.0s | - |
| q1_active_critical | PASS | complete | search_assets → list_alarms → search_procedures → get_operator_recommendations | 65960 / 4705 | $0.0793 | 28.1s | - |
| q2_compressors | PASS | complete | search_assets → summarize_alarms → correlate_alarms → list_alarms → search_procedures → get_operator_recommendations | 85654 / 4721 | $0.0989 | 30.6s | - |
| q3_priority | PASS | complete | list_alarms → score_alarm_priority → get_operator_recommendations → search_procedures | 36641 / 2501 | $0.0385 | 15.8s | - |
| q4_motor_trip | PASS | complete | get_alarm → get_operator_recommendations → search_procedures | 36086 / 2221 | $0.0346 | 15.4s | - |
| q5_procedure | PASS | complete | get_alarm → get_operator_recommendations → search_procedures | 36432 / 1984 | $0.0329 | 13.7s | - |
| q6_consistency | PASS | complete | get_alarm → get_operator_recommendations → search_procedures | 35759 / 2006 | $0.0318 | 14.6s | - |
