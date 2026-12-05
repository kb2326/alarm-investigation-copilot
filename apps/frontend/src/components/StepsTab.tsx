import { useEffect, useMemo, useState } from "react";
import { errorCount, type ConversationState, type RunState, type Step } from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import { CheckIcon, CrossIcon } from "./Icons";
import { JsonBlock } from "./JsonBlock";
import styles from "./TraceDrawer.module.css";

const TRUNCATION_LIMIT = 8000;

export interface StepsTabProps {
  state: ConversationState;
  /** Applied once when it changes: expand, scroll to, focus and highlight the row. */
  target: TraceTarget | null;
}

interface Hit {
  runIndex: number;
  callId: string;
}

/** Find the step a target names: by call id or by evidence id, in the target's run or newest first. */
function resolveStep(state: ConversationState, target: TraceTarget | null): Hit | null {
  if (!target || target.tab !== "steps" || !target.key) return null;
  const key = target.key;
  const indexes =
    target.runIndex !== undefined
      ? [target.runIndex]
      : state.runs.map((_, i) => state.runs.length - 1 - i);
  for (const runIndex of indexes) {
    const step = state.runs[runIndex]?.steps.find(
      (s) => s.callId === key || (s.evidenceId?.split(", ") ?? []).includes(key),
    );
    if (step) return { runIndex, callId: step.callId };
  }
  return null;
}

const rowId = (runIndex: number, callId: string) => `step-${runIndex}-${callId}`;

const STATUS: Record<Step["status"], React.ReactNode> = {
  ok: (
    <>
      <CheckIcon />
      ok
    </>
  ),
  error: (
    <>
      <CrossIcon />
      error
    </>
  ),
  running: "… running",
};

function StepRow({
  step,
  id,
  open,
  highlight,
  onToggle,
}: {
  step: Step;
  id: string;
  open: boolean;
  highlight: boolean;
  onToggle: () => void;
}) {
  const truncated = (step.result?.length ?? 0) >= TRUNCATION_LIMIT;
  const upstream = step.upstream ?? [];
  return (
    <li className={styles.row} data-highlight={highlight}>
      <button
        type="button"
        id={id}
        className={styles.rowToggle}
        aria-expanded={open}
        aria-controls={`${id}-detail`}
        onClick={onToggle}
      >
        <strong>{step.label}</strong>
        <span className={styles.mono}>{step.tool}</span>
        <span className={styles.status}>{STATUS[step.status]}</span>
        {step.durationMs !== undefined && (
          <span className={styles.badge}>{Math.round(step.durationMs)} ms</span>
        )}
        {(step.attempts ?? 0) > 1 && (
          <span className={styles.badge} title={`${step.attempts} attempts`}>
            {`⟳︎${step.attempts}`}
          </span>
        )}
        {step.evidenceId && <span className={styles.badge}>{step.evidenceId}</span>}
      </button>
      {open && (
        <div id={`${id}-detail`} className={styles.detail}>
          <h4>Request</h4>
          <JsonBlock value={step.args} label="request" />
          <h4>Response</h4>
          {step.result === undefined ? (
            <p className={styles.note}>No response yet</p>
          ) : (
            <>
              {truncated && <p className={styles.note}>Response truncated at 8 KB</p>}
              <JsonBlock value={step.result} label="response" />
            </>
          )}
          <h4>Raw upstream records</h4>
          {upstream.length === 0 ? (
            <p className={styles.note}>No Alarm API call</p>
          ) : (
            <JsonBlock value={upstream} label="upstream records" />
          )}
        </div>
      )}
    </li>
  );
}

function RunGroup({
  run,
  runIndex,
  open,
  onToggle,
  rowOpen,
  onToggleRow,
  hit,
}: {
  run: RunState;
  runIndex: number;
  open: boolean;
  onToggle: () => void;
  rowOpen: Record<string, boolean>;
  onToggleRow: (id: string) => void;
  hit: Hit | null;
}) {
  const errors = errorCount(run);
  const regionId = `run-${runIndex}-steps`;
  return (
    <section className={styles.run} aria-label={`Run ${runIndex + 1}`}>
      <button
        type="button"
        id={`run-${runIndex}`}
        className={styles.runToggle}
        aria-expanded={open}
        aria-controls={regionId}
        onClick={onToggle}
      >
        <span aria-hidden="true">{open ? "▾" : "▸"}</span>
        <span>
          Run {runIndex + 1}: {run.question || "(no question)"}
        </span>
        <span className={styles.badge}>
          {run.steps.length} steps{errors > 0 ? ` · ${errors} failed` : ""}
        </span>
      </button>
      {open && (
        <div id={regionId}>
          <ul className={styles.list}>
            {run.steps.map((step) => {
              const id = rowId(runIndex, step.callId);
              return (
                <StepRow
                  key={step.callId}
                  step={step}
                  id={id}
                  open={rowOpen[id] ?? false}
                  highlight={hit?.runIndex === runIndex && hit.callId === step.callId}
                  onToggle={() => onToggleRow(id)}
                />
              );
            })}
            {run.modelTurns.map((turn) => (
              <li key={`turn-${turn.turn}`} className={`${styles.row} ${styles.plain}`}>
                Model turn {turn.turn} · {Math.round(turn.latency_ms)} ms · {turn.input_tokens} in /{" "}
                {turn.output_tokens} out tokens
              </li>
            ))}
            {run.checker.map((check) => (
              <li key={`check-${check.attempt}`} className={`${styles.row} ${styles.plain}`}>
                Checker attempt {check.attempt}:{" "}
                {check.passed ? (
                  <>
                    <CheckIcon />
                    passed
                  </>
                ) : (
                  <>
                    <CrossIcon />
                    failed
                  </>
                )}
                {check.issues.length > 0 && (
                  <ul>
                    {check.issues.map((issue, i) => (
                      <li key={i}>{issue}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

/** Tool calls, model turns and checker results for the whole conversation, newest run first. */
export function StepsTab({ state, target }: StepsTabProps) {
  const [runOpen, setRunOpen] = useState<Record<number, boolean>>({});
  const [rowOpen, setRowOpen] = useState<Record<string, boolean>>({});
  const [focusToken, setFocusToken] = useState(0);
  const hit = useMemo(() => resolveStep(state, target), [state, target]);
  const last = state.runs.length - 1;
  const hitRun = hit?.runIndex;
  const hitCall = hit?.callId;
  const targetRun = target?.tab === "steps" ? target.runIndex : undefined;

  // Apply a new target while rendering (the documented alternative to an effect that sets
  // state): expand its run and row; the effect below then moves focus once they are in the DOM.
  const [applied, setApplied] = useState<TraceTarget | null | undefined>(undefined);
  if (target !== applied) {
    setApplied(target);
    if (target && target.tab === "steps") {
      const runIndex = hitRun ?? targetRun;
      if (runIndex !== undefined) setRunOpen((prev) => ({ ...prev, [runIndex]: true }));
      if (hitRun !== undefined && hitCall !== undefined) {
        setRowOpen((prev) => ({ ...prev, [rowId(hitRun, hitCall)]: true }));
      }
      setFocusToken((n) => n + 1);
    }
  }

  useEffect(() => {
    if (focusToken === 0) return;
    const el =
      hitRun !== undefined && hitCall !== undefined
        ? document.getElementById(rowId(hitRun, hitCall))
        : targetRun !== undefined
          ? document.getElementById(`run-${targetRun}`)
          : null;
    el?.focus();
    el?.scrollIntoView?.({ block: "nearest" });
    // Only a new target (token) moves focus, not later state changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusToken]);

  if (state.runs.length === 0) return <p className={styles.note}>No steps yet</p>;

  return (
    <div>
      {state.runs
        .map((run, runIndex) => ({ run, runIndex }))
        .reverse()
        .map(({ run, runIndex }) => (
          <RunGroup
            key={`${runIndex}-${run.runId}`}
            run={run}
            runIndex={runIndex}
            open={runOpen[runIndex] ?? runIndex === last}
            onToggle={() =>
              setRunOpen((prev) => ({
                ...prev,
                [runIndex]: !(prev[runIndex] ?? runIndex === last),
              }))
            }
            rowOpen={rowOpen}
            onToggleRow={(id) => setRowOpen((prev) => ({ ...prev, [id]: !prev[id] }))}
            hit={hit}
          />
        ))}
    </div>
  );
}
