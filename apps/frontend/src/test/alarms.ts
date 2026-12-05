import type { AlarmListOut, AlarmOut } from "../api/contracts";

export function makeAlarm(overrides: Partial<AlarmOut> = {}): AlarmOut {
  return {
    alarm_id: "ALM-000101",
    asset_id: "BFP-101",
    alarm_name: "Discharge Pressure Low",
    alarm_type: "process",
    severity: "high",
    status: "active",
    priority: 2,
    start_time: new Date(Date.now() - 12 * 60_000).toISOString(),
    end_time: null,
    ack_time: null,
    value: 38.2,
    limit: 45,
    unit_of_measure: "bar",
    site: "Plant A",
    unit: "Boiler House",
    ...overrides,
  };
}

export function makeAlarmList(alarms: AlarmOut[]): AlarmListOut {
  return { alarms, returned: alarms.length, total_items: alarms.length, truncated: false };
}
