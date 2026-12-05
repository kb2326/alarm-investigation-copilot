import { useState } from "react";
import { AlarmList } from "./components/AlarmList";
import { AppShell } from "./components/AppShell";
import { Conversation } from "./components/Conversation";
import { useAlarms } from "./state/useAlarms";
import { useConversation } from "./state/useConversation";

/**
 * Composes the three regions. The trace drawer arrives in Task 9; until then the drawer slot is
 * a placeholder and any trace link only opens it.
 */
export default function App() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const conversation = useConversation();
  const alarms = useAlarms();
  return (
    <AppShell
      drawerOpen={drawerOpen}
      alarmCount={alarms.data?.alarms.length ?? 0}
      alarms={
        <AlarmList
          onInvestigate={(a) => void conversation.investigate(a)}
          disabled={conversation.busy}
        />
      }
      conversation={
        <Conversation
          state={conversation.state}
          busy={conversation.busy}
          onSend={(text) => void conversation.send(text)}
          onRetry={() => void conversation.retry()}
          onReset={conversation.reset}
          onOpenTrace={() => setDrawerOpen(true)}
        />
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
