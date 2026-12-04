"""KPI definitions for GET /analytics/kpi-definitions (the KPIs /alarms/summary computes)."""

KPI_DEFINITIONS: list[dict[str, str]] = [
    {
        "name": "alarm_count",
        "definition": "Number of alarms that started in the time range",
        "formula": "count(alarms)",
        "unit": "alarms",
    },
    {
        "name": "recurring_rate",
        "definition": "Share of alarms whose asset and name also occurred in the prior 24 hours",
        "formula": "count(alarms with same asset+name in prior 24 h) / count(alarms)",
        "unit": "ratio",
    },
    {
        "name": "avg_ack_delay",
        "definition": "Mean time from alarm start to acknowledgement, over acknowledged alarms",
        "formula": "mean(ack_time - start_time)",
        "unit": "seconds",
    },
    {
        "name": "critical_count",
        "definition": "Number of critical-severity alarms",
        "formula": "count(alarms where severity = critical)",
        "unit": "alarms",
    },
    {
        "name": "suppression_candidate_rate",
        "definition": "Share of alarms cleared in under 60 s (suppression or delay candidates)",
        "formula": "count(alarms where end_time - start_time < 60 s) / count(alarms)",
        "unit": "ratio",
    },
]
