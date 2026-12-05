import styles from "./SeverityBadge.module.css";

export type Severity = "critical" | "high" | "medium";

/** One shape per level, so severity never depends on colour alone. */
function Shape({ severity }: { severity: Severity }) {
  switch (severity) {
    case "critical":
      return <polygon points="6,1 11,11 1,11" />; // triangle
    case "high":
      return <polygon points="6,0.5 11.5,6 6,11.5 0.5,6" />; // diamond
    case "medium":
      return <rect x="1.5" y="1.5" width="9" height="9" />; // square
  }
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={`${styles.badge} ${styles[severity]}`}>
      <svg viewBox="0 0 12 12" aria-hidden="true" focusable="false">
        <Shape severity={severity} />
      </svg>
      {severity}
    </span>
  );
}
