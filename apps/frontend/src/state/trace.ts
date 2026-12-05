/** Where the trace drawer should open. Shared by the answer card, progress block and drawer. */
export interface TraceTarget {
  tab: "steps" | "sources" | "tools";
  runIndex?: number;
  key?: string;
}
