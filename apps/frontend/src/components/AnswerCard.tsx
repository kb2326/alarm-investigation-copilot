import type { RunState } from "../state/runReducer";
import type { TraceTarget } from "./RunProgress";

export interface AnswerCardProps {
  run: RunState;
  runIndex: number;
  onOpenTrace: (target?: TraceTarget) => void;
}

/** Placeholder boundary: Task 8 replaces the body with the real structured card. */
export function AnswerCard({ run }: AnswerCardProps) {
  if (!run.answer) return null;
  return <pre style={{ whiteSpace: "pre-wrap" }}>{run.answer.card.what_we_saw}</pre>;
}
