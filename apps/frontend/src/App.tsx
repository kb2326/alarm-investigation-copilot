import { useState } from "react";
import { AlarmList } from "./components/AlarmList";
import { AppShell } from "./components/AppShell";
import { Conversation } from "./components/Conversation";
import { TraceDrawer } from "./components/TraceDrawer";
import { useMediaQuery } from "./state/useMediaQuery";
import { useAlarms } from "./state/useAlarms";
import { useConversation } from "./state/useConversation";
import { traceCount } from "./state/runReducer";
import type { TraceTarget } from "./state/trace";

const DRAWER_KEY = "trace-drawer-open";

function readPreference(): boolean {
  try {
    return window.localStorage.getItem(DRAWER_KEY) === "true";
  } catch {
    return false;
  }
}

function savePreference(open: boolean): void {
  try {
    window.localStorage.setItem(DRAWER_KEY, String(open));
  } catch {
    // Storage can be blocked; the preference is then just not remembered.
  }
}

/** Composes the regions and owns the trace drawer's open state and where it opens. */
export default function App() {
  const [preferred, setPreferred] = useState(readPreference);
  // The saved preference only opens the drawer where it pushes the layout (wide). Medium and
  // narrow show it as a modal sheet that would grab focus on load.
  const wide = useMediaQuery("(min-width: 1280px)");
  const [drawerOpen, setDrawerOpen] = useState(preferred && wide);
  const [traceTarget, setTraceTarget] = useState<TraceTarget | null>(null);
  const conversation = useConversation();
  const alarms = useAlarms();
  const total = conversation.state.runs.reduce((n, r) => n + traceCount(r), 0);

  // A chip, procedure or footer click opens the drawer at its target without touching the
  // saved preference; only the header toggle and the close button do that.
  function openTrace(target: TraceTarget = { tab: "steps" }) {
    setTraceTarget({ ...target });
    setDrawerOpen(true);
  }

  function resetTrace() {
    setTraceTarget(null);
    conversation.reset();
  }

  function toggleDrawer() {
    const next = !drawerOpen;
    setDrawerOpen(next);
    setPreferred(next);
    savePreference(next);
    if (next) setTraceTarget(null);
  }

  function closeDrawer() {
    setDrawerOpen(false);
    // Closing a drawer the user keeps open by preference is an explicit choice to close it.
    if (preferred) {
      setPreferred(false);
      savePreference(false);
    }
  }

  return (
    <AppShell
      drawerOpen={drawerOpen}
      alarmCount={alarms.data?.alarms.length ?? 0}
      headerActions={
        <button
          type="button"
          id="trace-toggle"
          aria-expanded={drawerOpen}
          aria-controls={drawerOpen ? "trace-drawer" : undefined}
          onClick={toggleDrawer}
        >
          Trace ({total})
        </button>
      }
      alarms={(showInvestigation) => (
        <AlarmList
          onInvestigate={(a) => {
            showInvestigation();
            setTraceTarget(null);
            void conversation.investigate(a);
          }}
          disabled={conversation.busy}
        />
      )}
      conversation={
        <Conversation
          state={conversation.state}
          busy={conversation.busy}
          onSend={(text) => void conversation.send(text)}
          onRetry={() => void conversation.retry()}
          onReset={resetTrace}
          onOpenTrace={openTrace}
        />
      }
      drawer={(mode) => (
        <TraceDrawer
          open
          mode={mode}
          target={traceTarget}
          state={conversation.state}
          onClose={closeDrawer}
        />
      )}
    />
  );
}
