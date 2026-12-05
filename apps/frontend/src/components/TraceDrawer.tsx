import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { errorCount, type ConversationState } from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import { SourcesTab } from "./SourcesTab";
import { StepsTab } from "./StepsTab";
import styles from "./TraceDrawer.module.css";
import { ToolsTab } from "./ToolsTab";

export type DrawerMode = "wide" | "medium" | "narrow";

export interface TraceDrawerProps {
  open: boolean;
  target: TraceTarget | null;
  state: ConversationState;
  onClose: () => void;
  /** Medium and narrow overlay the conversation, so the drawer is modal there. */
  mode?: DrawerMode;
}

const TABS = ["steps", "sources", "tools"] as const;
type Tab = (typeof TABS)[number];

const FOCUSABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

function Drawer({ target, state, onClose, mode = "wide" }: Omit<TraceDrawerProps, "open">) {
  const overlay = mode !== "wide";
  const [opener] = useState(() => document.activeElement);
  const [tab, setTab] = useState<Tab>(target?.tab ?? "steps");
  // The target is applied once; a manual tab switch drops it so it cannot pull focus back.
  const [active, setActive] = useState<TraceTarget | null>(target);
  const dialog = useRef<HTMLElement>(null);
  const [prevTarget, setPrevTarget] = useState(target);
  if (target !== prevTarget) {
    setPrevTarget(target);
    setActive(target);
    if (target) setTab(target.tab);
  }

  const steps = state.runs.reduce((n, r) => n + r.steps.length, 0);
  const errors = state.runs.reduce((n, r) => n + errorCount(r), 0);

  function close() {
    if (opener instanceof HTMLElement && opener.isConnected && opener !== document.body) {
      opener.focus();
    } else {
      // The opener is gone (or was nothing): the header toggle is the stable place to land.
      document.getElementById("trace-toggle")?.focus();
    }
    onClose();
  }

  const closeRef = useRef(close);
  useEffect(() => {
    closeRef.current = close;
  });

  useEffect(() => {
    // Child tabs focus their target row first; otherwise focus lands on the dialog itself.
    const el = dialog.current;
    if (el && !el.contains(document.activeElement)) el.focus();
  }, []);

  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (overlay || dialog.current?.contains(document.activeElement)) closeRef.current();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [overlay]);

  function onDialogKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (!overlay || event.key !== "Tab") return;
    const items = [...(dialog.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])].filter(
      (el) => !el.hasAttribute("disabled"),
    );
    const first = items[0];
    const lastItem = items[items.length - 1];
    if (!first || !lastItem) return;
    if (
      event.shiftKey &&
      (document.activeElement === first || document.activeElement === dialog.current)
    ) {
      event.preventDefault();
      lastItem.focus();
    } else if (!event.shiftKey && document.activeElement === lastItem) {
      event.preventDefault();
      first.focus();
    }
  }

  function onTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length] ?? tab;
    setActive(null);
    setTab(next);
    document.getElementById(`trace-tab-${next}`)?.focus();
  }

  const labels: Record<Tab, string> = {
    steps: `Steps (${steps} · ${errors} errors)`,
    sources: "Sources",
    tools: "Tools",
  };

  return (
    <aside
      ref={dialog}
      id="trace-drawer"
      role="dialog"
      aria-label="Trace"
      aria-modal={overlay ? true : undefined}
      tabIndex={-1}
      className={styles.drawer}
      onKeyDown={onDialogKeyDown}
    >
      <div className={styles.head}>
        <h2 className={styles.title}>Trace</h2>
        <button type="button" onClick={close}>
          Close trace
        </button>
      </div>
      <div role="tablist" aria-label="Trace sections" className={styles.tabs}>
        {TABS.map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`trace-tab-${id}`}
            aria-selected={tab === id}
            aria-controls="trace-panel"
            tabIndex={tab === id ? 0 : -1}
            className={styles.tab}
            onClick={() => {
              setActive(null);
              setTab(id);
            }}
            onKeyDown={onTabKeyDown}
          >
            {labels[id]}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id="trace-panel"
        aria-labelledby={`trace-tab-${tab}`}
        className={styles.content}
      >
        {tab === "steps" && <StepsTab state={state} target={active} />}
        {tab === "sources" && <SourcesTab state={state} target={active} />}
        {tab === "tools" && <ToolsTab />}
      </div>
    </aside>
  );
}

/** The trace drawer: mounts while open, so its opener is captured on open and refocused on close. */
export function TraceDrawer({ open, ...rest }: TraceDrawerProps) {
  return open ? <Drawer {...rest} /> : null;
}
