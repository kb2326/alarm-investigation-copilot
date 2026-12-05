import { Fragment, type ReactNode } from "react";
import type { Action, Cause, Consistency, Citation } from "../api/contracts";
import {
  errorCount,
  findEvidence,
  traceCount,
  type ConversationState,
  type RunState,
} from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import { SeverityBadge } from "./SeverityBadge";
import { Chip } from "./Chip";
import styles from "./AnswerCard.module.css";

export interface AnswerCardProps {
  run: RunState;
  runIndex: number;
  conversation: ConversationState;
  onOpenTrace: (target?: TraceTarget) => void;
}

const URGENCY: { key: Action["urgency"]; label: string }[] = [
  { key: "immediate", label: "Immediate" },
  { key: "short_term", label: "Short term" },
  { key: "follow_up", label: "Follow-up" },
];

const BASIS: Record<Action["basis"], string> = { api: "API", procedure: "Procedure", both: "Both" };
const CONFIDENCE_STEPS: Record<Cause["confidence"], number> = { high: 3, medium: 2, low: 1 };
const VERDICT: Record<Consistency["verdict"], string> = {
  consistent: "Consistent",
  conflict: "Conflict",
  not_covered: "Not covered by the procedure",
};

function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function formatDate(iso: string): string {
  return iso.slice(0, 16).replace("T", " ");
}

function windowText(window: string): string {
  const [start, end] = window.split("/");
  return end ? `${formatDate(start!)} to ${formatDate(end)}` : window;
}

type Severity = "critical" | "high" | "medium";
const isSeverity = (s: string): s is Severity => s === "critical" || s === "high" || s === "medium";

export function AnswerCard({ run, runIndex, conversation, onOpenTrace }: AnswerCardProps) {
  const answer = run.answer;
  if (!answer) return null;
  const { card, citations } = answer;

  // D ids are unique across a conversation (the backend ledger counts them conversation-wide),
  // so looking across every run is correct.
  const suspiciousIds = new Set(
    conversation.runs.flatMap((r) =>
      r.retrievals.flatMap((rt) => rt.passages.filter((p) => p.suspicious).map((p) => p.d_id)),
    ),
  );

  function open(id: string) {
    const ref = findEvidence(conversation, id);
    if (!ref) return;
    onOpenTrace({
      tab: ref.kind === "passage" ? "sources" : "steps",
      runIndex: ref.runIndex,
      key: ref.kind === "passage" ? id : ref.key,
    });
  }

  const chip = (id: string) => (
    <Chip
      key={id}
      id={id}
      citations={citations as Citation[]}
      suspicious={suspiciousIds.has(id)}
      resolvable={findEvidence(conversation, id) !== null}
      onOpen={open}
    />
  );

  const chips = (ids: readonly string[]) =>
    ids.length > 0 && <span className={styles.chips}>{ids.map(chip)}</span>;

  /** Text with inline [E#] / [D#] markers swapped for chips. Everything stays text. */
  function rich(text: string): ReactNode {
    return text.split(/(\[[ED]\d+\]|\([ED]\d+\))/).map((part, i) => {
      const m = /^[[(]([ED]\d+)[\])]$/.exec(part);
      return m ? <Fragment key={i}>{chip(m[1]!)}</Fragment> : <Fragment key={i}>{part}</Fragment>;
    });
  }

  const summary = card.alarm_summary;
  const maxCount = summary ? Math.max(1, ...summary.by_severity.map((s) => s.count)) : 1;
  const failed = errorCount(run);
  const traceN = traceCount(run);

  return (
    <article className={styles.card} aria-label="Investigation answer">
      {card.status === "partial" && (
        <div className={styles.banner} role="status">
          <p>Partial answer: some sources were unavailable</p>
          {card.gaps.length > 0 && (
            <ul>
              {card.gaps.map((gap, i) => (
                <li key={i}>{rich(gap)}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {card.status === "needs_clarification" && (
        <div className={styles.banner} role="status">
          <p>{card.clarifying_question ?? "More detail is needed to continue"}</p>
        </div>
      )}
      {(answer.checker_warnings?.length ?? 0) > 0 && (
        <div className={styles.banner} role="status">
          <p>Some items were removed because their evidence did not check out</p>
        </div>
      )}

      <section aria-labelledby={`saw-${runIndex}`} className={styles.section}>
        <h3 id={`saw-${runIndex}`}>What we saw</h3>
        <p>{rich(card.what_we_saw)}</p>
      </section>

      {summary && (
        <section aria-labelledby={`sum-${runIndex}`} className={styles.section}>
          <h3 id={`sum-${runIndex}`}>Alarm summary</h3>
          <p className={styles.meta}>
            {windowText(summary.window)} &middot; {summary.total} alarms
          </p>
          <ul className={styles.bars}>
            {summary.by_severity.map((s) => (
              <li key={s.severity} className={styles.barRow}>
                <span className={styles.barLabel}>
                  {isSeverity(s.severity) ? (
                    <SeverityBadge severity={s.severity} />
                  ) : (
                    <span>{s.severity}</span>
                  )}
                  <span>{s.count}</span>
                </span>
                <span className={styles.track} aria-hidden="true">
                  <span
                    className={`${styles.bar} ${isSeverity(s.severity) ? styles[s.severity] : ""}`}
                    style={{ width: `${(s.count / maxCount) * 100}%` }}
                  />
                </span>
              </li>
            ))}
          </ul>
          {summary.top_alarms.length > 0 && (
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Alarm</th>
                  <th scope="col">Count</th>
                  <th scope="col">Last seen</th>
                </tr>
              </thead>
              <tbody>
                {summary.top_alarms.map((a, i) => (
                  <tr key={i}>
                    <td>{a.alarm_name}</td>
                    <td>{a.count}</td>
                    <td>{formatDate(a.last_seen)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {card.likely_causes.length > 0 && (
        <section aria-labelledby={`cause-${runIndex}`} className={styles.section}>
          <h3 id={`cause-${runIndex}`}>Likely causes</h3>
          <ul className={styles.list}>
            {card.likely_causes.map((c, i) => (
              <li key={i}>
                <span>{rich(c.cause)}</span>{" "}
                <span className={styles.confidence}>
                  <span className={styles.meter} aria-hidden="true">
                    {[1, 2, 3].map((n) => (
                      <span
                        key={n}
                        className={n <= CONFIDENCE_STEPS[c.confidence] ? styles.on : styles.off}
                      />
                    ))}
                  </span>
                  <span>{c.confidence}</span>
                </span>{" "}
                {chips(c.evidence)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {card.consequence && (
        <section aria-labelledby={`cons-${runIndex}`} className={styles.section}>
          <h3 id={`cons-${runIndex}`}>Consequence</h3>
          <p>
            {rich(card.consequence.text)} {chips(card.consequence.evidence)}
          </p>
        </section>
      )}

      {card.recommended_actions.length > 0 && (
        <section aria-labelledby={`act-${runIndex}`} className={styles.section}>
          <h3 id={`act-${runIndex}`}>Recommended actions</h3>
          {URGENCY.map(({ key, label }) => {
            const items = card.recommended_actions.filter((a) => a.urgency === key);
            if (items.length === 0) return null;
            return (
              <div key={key}>
                <h4>{label}</h4>
                <ul className={styles.list}>
                  {items.map((a, i) => (
                    <li key={i}>
                      <span>{rich(a.action)}</span>{" "}
                      <span className={styles.tag}>{BASIS[a.basis]}</span> {chips(a.evidence)}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </section>
      )}

      {card.consistency.length > 0 && (
        <section aria-labelledby={`cmp-${runIndex}`} className={styles.section}>
          <h3 id={`cmp-${runIndex}`}>API vs procedure</h3>
          {card.consistency.map((row, i) =>
            row.verdict === "conflict" ? (
              <div key={i} className={styles.conflict}>
                <p className={styles.conflictTitle}>
                  <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                    <path d="M8 1.5 15 14H1Z M8 6v4 M8 11.5v1" />
                  </svg>
                  Conflict
                </p>
                <div className={styles.sides}>
                  <div>
                    <p className={styles.sideLabel}>API recommends</p>
                    <p>{rich(row.api_recommendation)}</p>
                  </div>
                  <div>
                    <p className={styles.sideLabel}>Procedure says</p>
                    <p>{rich(row.document_guidance)}</p>
                  </div>
                </div>
                <p className={styles.governs}>Procedure governs; the operator decides</p>
                {chips(row.evidence)}
              </div>
            ) : (
              <div key={i} className={styles.plainRow}>
                <p className={styles.sideLabel}>{VERDICT[row.verdict]}</p>
                <p>
                  {rich(row.api_recommendation)} / {rich(row.document_guidance)}{" "}
                  {chips(row.evidence)}
                </p>
              </div>
            ),
          )}
        </section>
      )}

      {card.procedures.length > 0 && (
        <section aria-labelledby={`proc-${runIndex}`} className={styles.section}>
          <h3 id={`proc-${runIndex}`}>Procedures</h3>
          <ul className={styles.list}>
            {card.procedures.map((p, i) => (
              <li key={i}>
                <button
                  type="button"
                  className={styles.procedure}
                  onClick={() => onOpenTrace({ tab: "sources", key: p.doc_id })}
                >
                  {p.doc_id}: {p.title}, {p.section_path}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {card.gaps.length > 0 && card.status !== "partial" && (
        <section aria-labelledby={`gaps-${runIndex}`} className={styles.section}>
          <h3 id={`gaps-${runIndex}`}>Gaps</h3>
          <ul className={styles.list}>
            {card.gaps.map((gap, i) => (
              <li key={i}>{rich(gap)}</li>
            ))}
          </ul>
        </section>
      )}

      <footer className={styles.footer}>
        <span>
          {run.status}
          {run.durationMs !== undefined && <> &middot; {formatDuration(run.durationMs)}</>}
        </span>
        <button type="button" onClick={() => onOpenTrace({ tab: "steps", runIndex })}>
          Trace ({traceN})
        </button>
        {failed > 0 && (
          <span
            className={styles.errorBadge}
            aria-label={`${failed} failed step${failed === 1 ? "" : "s"}`}
          >
            {failed}
          </span>
        )}
      </footer>
    </article>
  );
}
