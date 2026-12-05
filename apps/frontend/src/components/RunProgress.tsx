import { useState } from "react";
import { errorCount, progressText, type RunState } from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import styles from "./RunProgress.module.css";

/** What a screen reader hears: the run starting and the answer arriving, nothing between. */
export function announcement(run: RunState | undefined): string {
  if (!run) return "";
  if (run.answer) return "Answer ready";
  return run.status === "running" ? "Investigation started" : "";
}

export interface RunProgressProps {
  run: RunState;
  onOpenTrace: (target?: TraceTarget) => void;
  /** Render the polite live region here. The conversation view owns a persistent one instead. */
  announce?: boolean;
}

/** "Plan: <intent> (n steps)" disclosure; shown while running and kept above the answer. */
export function PlanLine({ run }: { run: RunState }) {
  const [open, setOpen] = useState(false);
  if (!run.plan) return null;
  const total = run.plan.steps.length;
  return (
    <div className={styles.planBlock}>
      <button
        type="button"
        className={styles.plan}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span aria-hidden="true">{open ? "▾" : "▸"} </span>
        Plan: {run.plan.intent} ({total} {total === 1 ? "step" : "steps"})
      </button>
      {open && (
        <ol className={styles.steps}>
          {run.plan.steps.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      )}
    </div>
  );
}

export function RunProgress({ run, onOpenTrace, announce = true }: RunProgressProps) {
  const total = run.plan?.steps.length ?? 0;
  const done = Math.min(run.steps.filter((s) => s.status !== "running").length, total || Infinity);
  const failed = errorCount(run);
  const count = run.plan
    ? `${done} of ${total} steps`
    : `${run.steps.length} ${run.steps.length === 1 ? "step" : "steps"}`;

  return (
    <div className={styles.progress}>
      {announce && (
        <div className={styles.live} aria-live="polite">
          {announcement(run)}
        </div>
      )}
      <PlanLine run={run} />
      <div className={styles.line}>
        <span className={styles.text}>{progressText(run)}</span>
        <span className={styles.count}>{count}</span>
      </div>
      {run.plan ? (
        <div
          className={styles.bar}
          role="progressbar"
          aria-label="Investigation progress"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={done}
        >
          <div className={styles.fill} style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
        </div>
      ) : (
        <div
          className={`${styles.bar} ${styles.indeterminate}`}
          role="progressbar"
          aria-label="Investigation progress"
        >
          <div className={styles.fill} />
        </div>
      )}
      {failed > 0 && (
        <button type="button" className={styles.failed} onClick={() => onOpenTrace()}>
          {failed} {failed === 1 ? "step" : "steps"} failed
        </button>
      )}
    </div>
  );
}
