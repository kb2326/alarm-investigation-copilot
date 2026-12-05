import { useState, type ReactNode } from "react";
import { useMediaQuery } from "../state/useMediaQuery";
import styles from "../App.module.css";
import { StatusChips } from "./StatusChips";

export interface AppShellProps {
  /** Alarm list (Task 7). */
  alarms: ReactNode;
  /** Conversation and composer (Task 8). */
  conversation: ReactNode;
  /** Trace drawer (Task 9); only mounted while open. */
  drawer: ReactNode;
  drawerOpen: boolean;
  /** Count shown on the medium-width "Alarms (n)" button. */
  alarmCount?: number;
}

/**
 * Responsive three-region layout. Wide: alarms | conversation | drawer (pushes).
 * Medium: alarms side sheet and drawer overlay. Narrow: Alarms/Investigation tabs.
 */
export function AppShell({
  alarms,
  conversation,
  drawer,
  drawerOpen,
  alarmCount = 0,
}: AppShellProps) {
  const wide = useMediaQuery("(min-width: 1280px)");
  const narrow = useMediaQuery("(max-width: 767px)");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [tab, setTab] = useState<"alarms" | "investigation">("investigation");
  const mode = wide ? "wide" : narrow ? "narrow" : "medium";

  const showAlarms =
    mode === "wide" || (mode === "medium" && sheetOpen) || (mode === "narrow" && tab === "alarms");
  const showConversation = mode !== "narrow" || tab === "investigation";

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <h1 className={styles.title}>Alarm Investigation Copilot</h1>
        {mode === "medium" && (
          <button
            type="button"
            className={styles.toggle}
            aria-expanded={sheetOpen}
            aria-controls="alarms-region"
            onClick={() => setSheetOpen((open) => !open)}
          >
            Alarms ({alarmCount})
          </button>
        )}
        <StatusChips />
      </header>
      {mode === "narrow" && (
        <div role="tablist" aria-label="View" className={styles.tabs}>
          {(["alarms", "investigation"] as const).map((id) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`tab-${id}`}
              aria-selected={tab === id}
              aria-controls={id === "alarms" ? "alarms-region" : "investigation-region"}
              className={styles.tab}
              onClick={() => setTab(id)}
            >
              {id === "alarms" ? "Alarms" : "Investigation"}
            </button>
          ))}
        </div>
      )}
      <div className={`${styles.body} ${styles[mode]}`}>
        {showAlarms && (
          <aside id="alarms-region" aria-label="Alarms" className={styles.alarms}>
            {alarms}
          </aside>
        )}
        {showConversation && (
          <main
            id="investigation-region"
            aria-label="Investigation"
            className={styles.conversation}
          >
            {conversation}
          </main>
        )}
        {drawerOpen && (
          <section aria-label="Trace" className={styles.drawer}>
            {drawer}
          </section>
        )}
      </div>
    </div>
  );
}
