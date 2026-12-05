import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getTools } from "../api/client";
import type { ToolInfo } from "../api/contracts";
import { JsonBlock } from "./JsonBlock";
import styles from "./TraceDrawer.module.css";

const SOURCE: Record<ToolInfo["source"], string> = { mcp: "MCP", rag: "RAG", agent: "Agent" };

function ToolItem({ tool }: { tool: ToolInfo }) {
  const [open, setOpen] = useState(false);
  const id = `schema-${tool.name}`;
  return (
    <li className={styles.tool}>
      <div>
        <strong className={styles.mono}>{tool.name}</strong>{" "}
        <span className={styles.badge}>
          {SOURCE[tool.source]} · {tool.read_only ? "read-only" : "can write"}
        </span>
      </div>
      <p className={styles.note}>{tool.description}</p>
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        Input schema
      </button>
      {open && (
        <div id={id}>
          <JsonBlock value={tool.input_schema} label={`${tool.name} input schema`} />
        </div>
      )}
    </li>
  );
}

/** The discovery view: every tool the planner can see, from /api/tools. */
export function ToolsTab() {
  const { data, isPending, isError } = useQuery({ queryKey: ["tools"], queryFn: getTools });

  if (isPending) {
    return (
      <p role="status">
        <span className={styles.spinner} aria-hidden="true" />
        Loading tools…
      </p>
    );
  }
  if (isError) return <p className={styles.note}>Tools could not be loaded</p>;

  return (
    <div>
      {data.degraded && (
        <p role="status" className={styles.flag}>
          {data.degraded}
        </p>
      )}
      {data.tools.length === 0 ? (
        <p className={styles.note}>No tools discovered</p>
      ) : (
        <ul className={styles.list}>
          {data.tools.map((tool) => (
            <ToolItem key={tool.name} tool={tool} />
          ))}
        </ul>
      )}
    </div>
  );
}
