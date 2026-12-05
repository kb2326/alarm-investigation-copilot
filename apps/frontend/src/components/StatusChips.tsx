import { useQuery } from "@tanstack/react-query";
import { getHealth } from "../api/client";
import styles from "./StatusChips.module.css";

type Tone = "ok" | "off" | "wait";

function Icon({ tone }: { tone: Tone }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <circle cx="8" cy="8" r="6.5" />
      {tone === "ok" && <path d="M5 8.2l2.1 2.1L11 6.2" />}
      {tone === "off" && <path d="M5 8h6" />}
      {tone === "wait" && <path d="M8 4.5V8l2.2 1.4" />}
    </svg>
  );
}

function Chip({ tone, label, title }: { tone: Tone; label: string; title?: string }) {
  return (
    <li className={styles.chip} title={title}>
      <Icon tone={tone} />
      {label}
    </li>
  );
}

/** Service status from GET /api/health. Problems stay neutral: alarm colours are for alarms. */
export function StatusChips() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 30000,
  });

  let chips;
  if (data) {
    chips = (
      <>
        <Chip
          tone={data.mcp.reachable ? "ok" : "off"}
          label={data.mcp.reachable ? `MCP ready (${data.mcp.tools} tools)` : "MCP unavailable"}
        />
        <Chip
          tone={data.retrieval.ready ? "ok" : "off"}
          label={data.retrieval.ready ? "Documents ready" : "Documents unavailable"}
        />
        <Chip
          tone={data.llm.configured ? "ok" : "off"}
          label={data.llm.configured ? data.llm.model : "LLM not configured"}
          title={data.llm.configured ? `LLM model (${data.llm.provider})` : undefined}
        />
      </>
    );
  } else if (isError) {
    chips = <Chip tone="off" label="Backend unreachable" />;
  } else {
    chips = isPending && <Chip tone="wait" label="Checking services" />;
  }

  return (
    <ul className={styles.chips} aria-label="Service status">
      {chips}
    </ul>
  );
}
