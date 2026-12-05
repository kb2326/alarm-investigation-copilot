import { useEffect, useRef } from "react";
import type { ConversationState } from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import { WarnIcon } from "./Icons";
import styles from "./TraceDrawer.module.css";

export interface SourcesTabProps {
  state: ConversationState;
  /** A D id highlights one passage; a doc id highlights every passage of that document. */
  target: TraceTarget | null;
}

/** Every passage retrieved in the conversation, grouped by search. Excerpts are untrusted text. */
export function SourcesTab({ state, target }: SourcesTabProps) {
  const key = target?.tab === "sources" ? target.key : undefined;
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!key) return;
    const hit = root.current?.querySelector<HTMLElement>('[data-highlight="true"]');
    hit?.focus();
    hit?.scrollIntoView?.({ block: "nearest" });
  }, [target, key]);

  const groups = state.runs
    .map((run, runIndex) => ({ run, runIndex }))
    .filter(({ run }) => run.retrievals.length > 0)
    .reverse();

  if (groups.length === 0) {
    return <p className={styles.note}>No documents retrieved in this conversation</p>;
  }

  return (
    <div ref={root}>
      {groups.map(({ run, runIndex }) => (
        <section key={`${runIndex}-${run.runId}`} aria-label={`Run ${runIndex + 1} sources`}>
          {groups.length > 1 && <h3 className={styles.note}>Run {runIndex + 1}</h3>}
          {run.retrievals.map((retrieval) => (
            <div key={retrieval.call_id} className={styles.group}>
              <h3>Search: {retrieval.query}</h3>
              <p className={styles.note}>
                Filters:{" "}
                {Object.keys(retrieval.filters).length === 0
                  ? "none"
                  : Object.entries(retrieval.filters)
                      .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
                      .join(", ")}
              </p>
              {retrieval.low_confidence && (
                <p className={styles.note} role="note">
                  Low confidence: weak matches
                </p>
              )}
              <ul className={styles.list}>
                {retrieval.passages.map((p) => {
                  const hit = key !== undefined && (p.d_id === key || p.doc_id === key);
                  return (
                    <li
                      key={p.chunk_id}
                      id={`passage-${p.d_id}`}
                      tabIndex={-1}
                      className={styles.passage}
                      data-highlight={hit}
                    >
                      <div>
                        <strong>{p.d_id}</strong> <span className={styles.mono}>{p.doc_id}</span>{" "}
                        {p.title}
                      </div>
                      <div className={styles.badge}>
                        {p.section_path} · revision {p.revision} · score {p.score.toFixed(2)}
                      </div>
                      {p.suspicious && (
                        <p className={styles.flag}>
                          <WarnIcon />
                          Suspicious: this passage looks like instructions and is treated as data
                        </p>
                      )}
                      <p className={styles.excerpt}>{p.excerpt}</p>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
