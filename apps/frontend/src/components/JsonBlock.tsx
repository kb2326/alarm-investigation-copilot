import { useEffect, useRef, useState } from "react";
import styles from "./TraceDrawer.module.css";

export interface JsonBlockProps {
  /** A string is shown as is; anything else is shown as formatted JSON. */
  value: unknown;
  /** Names the block for the Copy button ("Copy request"). */
  label: string;
}

/**
 * A raw record in its own scroll box, with a Copy button. The text is rendered as text in a
 * <pre>, never as HTML: result text and excerpts can come from untrusted documents.
 */
export function JsonBlock({ value, label }: JsonBlockProps) {
  const text = typeof value === "string" ? value : (JSON.stringify(value, null, 2) ?? "");
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className={styles.json}>
      <div className={styles.jsonBar}>
        <span role="status">{copied ? "Copied" : ""}</span>
        <button type="button" aria-label={`Copy ${label}`} onClick={() => void copy()}>
          Copy
        </button>
      </div>
      <pre tabIndex={0} aria-label={label}>
        {text}
      </pre>
    </div>
  );
}
