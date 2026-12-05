import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { ApiError, createConversation, streamMessage } from "../api/client";
import type { AlarmOut } from "../api/contracts";
import { conversationReducer, type ConversationState } from "./runReducer";

const initial: ConversationState = { runs: [] };

/** The text the user sees for a failed request. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409 && error.code === "busy")
      return "Still answering the previous message";
    if (error.status === 503 && error.code === "llm_not_configured")
      return "The copilot needs an LLM API key (LLM_API_KEY)";
    if (error.code === "network") return "Backend unreachable";
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong";
}

interface Sent {
  text: string;
  alarmId?: string;
}

export interface UseConversation {
  state: ConversationState;
  busy: boolean;
  send: (text: string, alarmId?: string) => Promise<void>;
  investigate: (alarm: AlarmOut) => Promise<void>;
  retry: () => Promise<void>;
  reset: () => void;
}

/**
 * Owns one conversation: the run state, the stream, the abort controller. One run at a time;
 * send, investigate and retry are ignored while a run is in flight; resetting aborts it.
 */
export function useConversation(): UseConversation {
  const [state, dispatch] = useReducer(conversationReducer, initial);
  const [busy, setBusy] = useState(false);
  const conversationId = useRef<string | undefined>(undefined);
  const controllerRef = useRef<AbortController | null>(null);
  const last = useRef<Sent | null>(null);

  useEffect(
    () => () => {
      controllerRef.current?.abort();
    },
    [],
  );

  const start = useCallback(async (message: Sent, fresh: boolean) => {
    // One run at a time (spec 9): a call while a run is in flight, or its conversation is
    // still being created, is a no-op. Only reset() aborts.
    if (controllerRef.current) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    last.current = message;
    if (fresh) {
      conversationId.current = undefined;
      // Clears the centre at once; the real id arrives with the run_started event.
      dispatch({ type: "reset", conversationId: "" });
    }
    dispatch({ type: "user_message", question: message.text });
    setBusy(true);
    try {
      if (!conversationId.current) {
        const id = await createConversation();
        if (controller.signal.aborted) return;
        conversationId.current = id;
      }
      const body = { text: message.text, alarm_id: message.alarmId };
      for await (const event of streamMessage(conversationId.current, body, controller.signal)) {
        if (controller.signal.aborted) return;
        dispatch({ type: "event", event });
      }
      if (controller.signal.aborted) return;
      dispatch({ type: "stream_closed" });
    } catch (error) {
      if (controller.signal.aborted) return;
      dispatch({ type: "request_failed", message: errorMessage(error) });
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        setBusy(false);
      }
    }
  }, []);

  const send = useCallback(
    (text: string, alarmId?: string) => start({ text, alarmId }, false),
    [start],
  );

  const investigate = useCallback(
    (alarm: AlarmOut) =>
      start(
        {
          text: `Investigate alarm ${alarm.alarm_id}: ${alarm.alarm_name} on ${alarm.asset_id}`,
          alarmId: alarm.alarm_id,
        },
        true,
      ),
    [start],
  );

  const retry = useCallback(async () => {
    if (last.current) await start(last.current, false);
  }, [start]);

  const reset = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    conversationId.current = undefined;
    last.current = null;
    setBusy(false);
    dispatch({ type: "reset", conversationId: "" });
  }, []);

  return { state, busy, send, investigate, retry, reset };
}
