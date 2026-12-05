import { useEffect, useRef, useState, type FormEvent } from "react";
import type { ConversationState } from "../state/runReducer";
import { AnswerCard } from "./AnswerCard";
import type { TraceTarget } from "../state/trace";
import { announcement, PlanLine, RunProgress } from "./RunProgress";
import styles from "./Conversation.module.css";

export interface ConversationProps {
  state: ConversationState;
  busy: boolean;
  onSend: (text: string) => void;
  onRetry: () => void;
  onReset: () => void;
  onOpenTrace: (target?: TraceTarget) => void;
}

export function Conversation({
  state,
  busy,
  onSend,
  onRetry,
  onReset,
  onOpenTrace,
}: ConversationProps) {
  const [text, setText] = useState("");
  const lastRun = state.runs[state.runs.length - 1];
  const inputRef = useRef<HTMLInputElement>(null);
  const needsClarification = lastRun?.answer?.card.status === "needs_clarification";
  const lastRunId = lastRun?.runId;

  // A clarifying question is answered in the composer, so move focus there.
  useEffect(() => {
    if (needsClarification) inputRef.current?.focus();
  }, [needsClarification, lastRunId]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    onSend(trimmed);
    setText("");
  }

  return (
    <div className={styles.conversation}>
      <div className={styles.live} aria-live="polite">
        {announcement(lastRun)}
      </div>
      <div className={styles.toolbar}>
        <button type="button" onClick={onReset}>
          New investigation
        </button>
      </div>
      <div className={styles.messages}>
        {state.runs.length === 0 && (
          <p className={styles.hint}>Pick an alarm and press Investigate, or ask a question</p>
        )}
        {state.runs.map((run, index) => (
          <section key={run.runId || `pending-${index}`} className={styles.turn}>
            <p className={styles.question}>{run.question}</p>
            {run.status === "running" ? (
              <RunProgress run={run} onOpenTrace={onOpenTrace} announce={false} />
            ) : (
              <>
                <PlanLine run={run} />
                <AnswerCard
                  run={run}
                  runIndex={index}
                  conversation={state}
                  onOpenTrace={onOpenTrace}
                />
              </>
            )}
            {run.status !== "running" && run.error && (
              <div className={styles.error} role="alert">
                <p>{run.error.message}</p>
                {index === state.runs.length - 1 && run.error.retryable && (
                  <button type="button" disabled={busy} onClick={onRetry}>
                    Retry
                  </button>
                )}
              </div>
            )}
          </section>
        ))}
      </div>
      <form className={styles.composer} onSubmit={submit}>
        <label htmlFor="composer-input" className={styles.label}>
          Ask a follow-up
        </label>
        <input
          id="composer-input"
          ref={inputRef}
          className={styles.input}
          placeholder="Ask a follow-up…"
          value={text}
          disabled={busy}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={busy}>
          Send
        </button>
      </form>
    </div>
  );
}
