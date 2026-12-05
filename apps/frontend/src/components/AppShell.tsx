import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { useMediaQuery } from "../state/useMediaQuery";
import styles from "../App.module.css";
import { StatusChips } from "./StatusChips";

export type LayoutMode = "wide" | "medium" | "narrow";

export interface AppShellProps {
  /** Alarm list. A function receives `showInvestigation`, which narrow layouts need after an action. */
  alarms: ReactNode | ((showInvestigation: () => void) => ReactNode);
  /** Conversation and composer (Task 8). */
  conversation: ReactNode;
  /** Trace drawer; only mounted while open. Told the layout mode so it knows if it overlays. */
  drawer: (mode: LayoutMode) => ReactNode;
  drawerOpen: boolean;
  /** Header control for the drawer's open/close preference. */
  headerActions?: ReactNode;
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
  headerActions,
}: AppShellProps) {
  const wide = useMediaQuery("(min-width: 1280px)");
  const narrow = useMediaQuery("(max-width: 767px)");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [tab, setTab] = useState<"alarms" | "investigation">("investigation");
  const mode: LayoutMode = wide ? "wide" : narrow ? "narrow" : "medium";
  const sheetShown = mode === "medium" && sheetOpen;

  // Esc closes the medium side sheet and hands focus back to its toggle. While the modal
  // drawer is open it owns Esc, so the sheet leaves it alone.
  useEffect(() => {
    if (!sheetShown || drawerOpen) return;
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key !== "Escape") return;
      setSheetOpen(false);
      document.getElementById("alarms-toggle")?.focus();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [sheetShown, drawerOpen]);

  const tabIds = ["alarms", "investigation"] as const;

  function onTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const next = tabIds[(tabIds.indexOf(tab) + step + tabIds.length) % tabIds.length] ?? tab;
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  // Both regions stay mounted so aria-controls always points at a real element; the
  // inactive one is hidden (which also removes it from the accessibility tree).
  const alarmsRegion = (
    <aside
      id="alarms-region"
      aria-label="Alarms"
      className={styles.alarms}
      hidden={mode === "medium" && !sheetOpen}
    >
      {typeof alarms === "function"
        ? alarms(() => {
            setTab("investigation");
            setSheetOpen(false);
          })
        : alarms}
    </aside>
  );
  const conversationRegion = (
    <main id="investigation-region" aria-label="Investigation" className={styles.conversation}>
      {conversation}
    </main>
  );

  return (
    <div className={styles.shell} data-layout={mode}>
      <div className={styles.top}>
        <header className={styles.header}>
          <h1 className={styles.title}>Alarm Investigation Copilot</h1>
          {mode === "medium" && (
            <button
              type="button"
              id="alarms-toggle"
              className={styles.toggle}
              aria-expanded={sheetOpen}
              aria-controls="alarms-region"
              onClick={() => setSheetOpen((open) => !open)}
            >
              Alarms ({alarmCount})
            </button>
          )}
          {headerActions}
          <StatusChips />
        </header>
        {mode === "narrow" && (
          <div role="tablist" aria-label="View" className={styles.tabs}>
            {tabIds.map((id) => (
              <button
                key={id}
                type="button"
                role="tab"
                id={`tab-${id}`}
                aria-selected={tab === id}
                aria-controls={`panel-${id}`}
                tabIndex={tab === id ? 0 : -1}
                className={styles.tab}
                onClick={() => setTab(id)}
                onKeyDown={onTabKeyDown}
              >
                {id === "alarms" ? "Alarms" : "Investigation"}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className={`${styles.body} ${styles[mode]}`}>
        {mode === "narrow" ? (
          <>
            <div
              role="tabpanel"
              id="panel-alarms"
              aria-labelledby="tab-alarms"
              className={styles.panel}
              hidden={tab !== "alarms"}
            >
              {alarmsRegion}
            </div>
            <div
              role="tabpanel"
              id="panel-investigation"
              aria-labelledby="tab-investigation"
              className={styles.panel}
              hidden={tab !== "investigation"}
            >
              {conversationRegion}
            </div>
          </>
        ) : (
          <>
            {alarmsRegion}
            {conversationRegion}
          </>
        )}
        {drawerOpen && <div className={styles.drawer}>{drawer(mode)}</div>}
      </div>
    </div>
  );
}
