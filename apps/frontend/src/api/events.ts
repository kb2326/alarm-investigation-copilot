import type {
  Answer,
  CheckerResult,
  ErrorEvent,
  ModelTurn,
  Plan,
  Retrieval,
  RunFinished,
  RunStarted,
  ToolCallFinished,
  ToolCallStarted,
  ToolsDiscovered,
} from "./contracts";

/** Every event the run stream can carry; `type` is the discriminator. */
export type RunEventT =
  | RunStarted
  | ToolsDiscovered
  | Plan
  | ToolCallStarted
  | ToolCallFinished
  | Retrieval
  | ModelTurn
  | CheckerResult
  | Answer
  | ErrorEvent
  | RunFinished;
