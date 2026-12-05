import { useState } from "react";
import { AppShell } from "./components/AppShell";

/**
 * Composes the three regions. Later tasks replace the placeholders: AlarmList (alarms),
 * Conversation (conversation) and TraceDrawer (drawer), and call setDrawerOpen from the
 * "Trace" button on an answer.
 */
export default function App() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  return (
    <AppShell
      drawerOpen={drawerOpen}
      alarmCount={0}
      alarms={<p>Alarm list goes here.</p>}
      conversation={
        <>
          <p>Conversation goes here.</p>
          <button type="button" onClick={() => setDrawerOpen(true)}>
            Open trace
          </button>
        </>
      }
      drawer={
        <>
          <p>Trace drawer goes here.</p>
          <button type="button" onClick={() => setDrawerOpen(false)}>
            Close trace
          </button>
        </>
      }
    />
  );
}
