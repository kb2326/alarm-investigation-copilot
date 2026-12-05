import { useId } from "react";
import type { Citation } from "../api/contracts";
import styles from "./Chip.module.css";

export const FLAG_TEXT = "flagged: possible injected instructions";
const EXCERPT_MAX = 300;

export interface ChipProps {
  id: string;
  citations: Citation[];
  onOpen: (id: string) => void;
  /** The id resolves to a step or passage in the run even though the answer has no citation. */
  resolvable?: boolean;
  suspicious?: boolean;
}

function clip(text: string): string {
  return text.length > EXCERPT_MAX ? `${text.slice(0, EXCERPT_MAX)}…` : text;
}

/** An evidence marker such as [E3] or [D1]; a button when the evidence can be opened. */
export function Chip({ id, citations, onOpen, resolvable = false, suspicious = false }: ChipProps) {
  const tipId = useId();
  const citation = citations.find((c) => c.id === id);
  if (!citation && !resolvable) return <span className={styles.plain}>[{id}]</span>;

  const tooltip = [
    citation?.label,
    citation?.excerpt ? clip(citation.excerpt) : undefined,
    suspicious ? FLAG_TEXT : undefined,
  ].filter((part): part is string => Boolean(part));

  return (
    <span className={styles.wrap}>
      <button
        type="button"
        className={`${styles.chip} ${suspicious ? styles.flagged : ""}`}
        aria-describedby={tooltip.length > 0 ? tipId : undefined}
        onClick={() => onOpen(id)}
      >
        [{id}]
        {suspicious && (
          <span className={styles.flag}>
            <svg viewBox="0 0 12 12" aria-hidden="true" focusable="false">
              <path d="M6 1 11 11H1Z M6 4.5v3 M6 9v.5" />
            </svg>
            flagged
          </span>
        )}
      </button>
      {tooltip.length > 0 && (
        <span role="tooltip" id={tipId} className={styles.tip}>
          {tooltip.map((line, i) => (
            <span key={i} className={styles.line}>
              {line}
            </span>
          ))}
        </span>
      )}
    </span>
  );
}
