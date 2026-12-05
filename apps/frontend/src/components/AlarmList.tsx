import { useEffect, useState } from "react";
import { clockText, ageText } from "../state/format";
import { useAlarms } from "../state/useAlarms";
import type { AlarmOut } from "../api/contracts";
import { SeverityBadge } from "./SeverityBadge";
import styles from "./AlarmList.module.css";

export interface AlarmListProps {
  onInvestigate: (alarm: AlarmOut) => void;
  disabled: boolean;
}

/** Wall-clock time, refreshed on an interval so ages stay current between refetches. */
function useNow(intervalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

const value = (n: number) => n.toFixed(1);

export function AlarmList({ onInvestigate, disabled }: AlarmListProps) {
  const query = useAlarms();
  const alarms = query.data?.alarms;
  const now = useNow(30_000);

  return (
    <section className={styles.list} aria-labelledby="alarm-list-title">
      <header className={styles.head}>
        <h2 id="alarm-list-title" className={styles.title}>
          Active alarms
        </h2>
        <button
          type="button"
          className={styles.refresh}
          aria-label="Refresh alarms"
          onClick={() => void query.refetch()}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false" width="16" height="16">
            <path
              d="M13 8a5 5 0 1 1-1.5-3.6M13 2v3.4h-3.4"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
            />
          </svg>
        </button>
      </header>
      {query.dataUpdatedAt > 0 && (
        <p className={styles.updated}>updated {clockText(query.dataUpdatedAt)}</p>
      )}
      {query.isError && alarms && (
        <p className={styles.stale} role="status">
          Stale: last refresh failed
        </p>
      )}
      {query.isPending && (
        <ul className={styles.rows} aria-busy="true">
          {[0, 1, 2, 3].map((i) => (
            <li
              key={i}
              className={styles.skeleton}
              data-testid="alarm-skeleton"
              aria-hidden="true"
            />
          ))}
        </ul>
      )}
      {query.isError && !alarms && (
        <div className={styles.banner} role="alert">
          <p>Alarm list unavailable (MCP server down)</p>
          <button type="button" onClick={() => void query.refetch()}>
            Retry
          </button>
        </div>
      )}
      {alarms && alarms.length === 0 && <p className={styles.empty}>No active alarms</p>}
      {alarms && alarms.length > 0 && (
        <ul className={styles.rows}>
          {alarms.map((alarm) => (
            <li key={alarm.alarm_id} className={styles.row}>
              <div className={styles.meta}>
                <SeverityBadge severity={alarm.severity} />
                <span className={styles.age}>{ageText(alarm.start_time, now)}</span>
              </div>
              <div className={styles.asset}>{alarm.asset_id}</div>
              <div className={styles.name}>{alarm.alarm_name}</div>
              <div className={styles.reading}>
                {`${value(alarm.value)} / ${value(alarm.limit)} ${alarm.unit_of_measure}`}
              </div>
              <button
                type="button"
                className={styles.investigate}
                aria-label={`Investigate ${alarm.asset_id} ${alarm.alarm_name}`}
                aria-disabled={disabled}
                onClick={() => {
                  if (!disabled) onInvestigate(alarm);
                }}
              >
                Investigate
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
