# Project Brief: Alarm Investigation Copilot

> Status: **brief agreed, design in progress**. The design doc will be written to
> `docs/superpowers/specs/` once the open questions at the end are answered.

---

## 1. The problem in plain words

Industrial plants (refineries, power plants) are full of equipment: pumps, boilers,
compressors, motors. Each machine raises **alarms** when something drifts out of range:
high pressure, high temperature, vibration, a motor trip.

Operators and reliability engineers struggle with two things:

1. **Too many alarms.** During an upset, dozens can fire at once, and many repeat.
2. **Knowledge is scattered.** The live data is in the alarm system. The *what to do* is in
   PDFs: operating procedures, maintenance manuals, troubleshooting guides and safety
   instructions.

A **copilot** brings both together. It looks at the alarm data, finds the right procedure, and
gives a recommendation that cites its evidence.

---

## 2. What every option requires (the common core)

All five options share the same mandatory core. Only the business focus changes.

| Part | What it means | Why it matters |
|---|---|---|
| **Alarm API simulator** | A small web API that pretends to be the plant's alarm system and serves synthetic data. The Postman collections (15 endpoints) define it exactly | The "real system" everything else connects to |
| **MCP server** | Wraps the API as tools an AI can discover and call (`search_assets`, `get_alarms`, …), with typed schemas, validation, auth, retries, timeouts, trace IDs and clear errors | MCP is the standard way to plug enterprise systems into AI |
| **MCP client** | The copilot discovers the tools and chains them, passing one tool's output into the next. It **must not** call the API directly | Shows real tool orchestration, not hard-coded calls |
| **Document RAG** | Ingest a small set of procedures and manuals: chunk them, index them, retrieve with filters, answer with **citations**, handle low confidence, and resist prompt injection hidden in documents | Grounds answers in approved documents |
| **Combined workflow** | One flow uses **both** MCP data and RAG documents in a single cited answer | Two separate demos count as incomplete |
| **GUI** | Chat, structured results, a visible tool trace, citations, and loading, error and empty states | Evaluators must see it working |
| **Quality** | Unit, MCP, RAG, orchestration, error-path and end-to-end tests, coverage, CI, Docker Compose, docs and a demo video of up to 10 minutes | 30% of the score is tests and packaging |

**Required acceptance scenario (the same for all five):**
> *Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 days,
> identify likely contributing factors, retrieve the relevant operating procedure, and provide
> recommended actions with source evidence.*

**Scoring:** Architecture 20% · MCP 20% · RAG 15% · Approach and completeness 15% ·
Tests and code quality 20% · Packaging and docs 10%.

**Red flags to avoid:** a stub MCP server, a copilot that bypasses MCP, RAG disconnected from
the workflow, no citations, hard-coded answers, committed secrets, no tests, writes without
approval, and a repo that can't run from its README.

---

## 3. The five options

### Option 1: Alarm Investigation and Procedure Guidance ✅ CHOSEN
**Question it answers:** *"Why is this machine alarming, and what should I do?"*
- Resolves the asset, pulls its alarms, metadata and related assets, runs correlation and
  priority scoring, gets the API's recommended actions, then checks them against the manuals.
- **MCP tools:** asset search, alarm retrieval, asset metadata, correlation, priority scoring,
  operator recommendations.
- **Documents:** operating procedures, maintenance manuals, troubleshooting guides, safety
  instructions.
- **GUI:** chat, alarm summary panel, likely causes and recommendations, citations, an
  expandable MCP trace, raw request/response inspection, error and retry visibility.
- **Analogy:** a doctor diagnosing a patient and checking the medical textbook.
- **Extra systems to build beyond the core:** none.

### Option 2: Alarm Rationalization and Standards Compliance
**Question it answers:** *"Which alarms are noise, and are we allowed to suppress them?"*
- Finds stale, nuisance and flooding alarms, computes KPIs, and checks suppression against
  alarm-philosophy and policy documents.
- **Extra work:** KPI cards, trend charts, a ranked table, export to JSON, CSV or Markdown.
- **Analogy:** cleaning up spammy phone notifications under company policy.

### Option 3: Incident and Ticket Enrichment
**Question it answers:** *"A serious alarm fired, so prepare a support ticket with full context."*
- Prioritises alarms, enriches with asset context, finds similar past tickets, attaches
  troubleshooting guides, drafts a ticket, and **requires approval** before creating it.
- **Extra work:** a ticketing system (Jira, ServiceNow, GitHub Issues or a mock), editable
  fields, a confirmation step, an audit trail.

### Option 4: Maintenance and Work-Order Intelligence
**Question it answers:** *"Which machines keep alarming but haven't been repaired?"*
- Joins alarm behaviour with work-order history from a database, plus equipment manuals.
- **Extra work:** a maintenance database or CMMS mock, matching records across the two
  sources, a query-plan view.

### Option 5: Multi-MCP Enterprise Operations
**Question it answers:** *"Use tools from several enterprise systems together."*
- At least **two** MCP servers (alarms plus ticketing, work orders, database or GitHub),
  chaining tools across servers.
- **Extra work:** a second server, cross-server discovery, an execution graph, schema
  inspection.

### Side-by-side

| Option | Extra beyond the core | Risk in ~3 days | Verdict |
|---|---|---|---|
| **1. Investigation** | Nothing | Lowest | ✅ **Chosen** |
| 2. Rationalization | Charts, KPIs, export | Medium | More UI work |
| 3. Tickets | Ticketing system, approval flow | Medium–High | Runner-up |
| 4. Maintenance | Database, record matching | Medium–High | Extra data model |
| 5. Multi-MCP | Second server, execution graph | Highest | Most moving parts |

---

## 4. Why Option 1

1. **The required acceptance scenario is Option 1.** Every option must demonstrate the
   "Boiler Feed Pump 101, 90 days, procedure, actions" flow. Choosing Option 1 means building
   the mandatory core once and putting all spare time into polish, not extra systems.
2. **The brief rewards depth over breadth:** *"A smaller, fully integrated MCP-plus-RAG
   solution is preferred over a broad but incomplete implementation."*
3. **It matches proven prior work.** The same architecture has been built before in another
   domain (see section 5), so the risk is low and every decision can be explained.
4. **It has the clearest story:** *tools measure, documents ground, the agent reasons, and
   every claim is cited.*

---

## 5. Prior work this builds on (patterns, not copied code)

From the author's public GitHub (`kb2326`):

| Need | Prior project | Pattern reused |
|---|---|---|
| MCP server with scopes, audit, error mapping | **claimlens** (`src/claimlens/mcp/`) | A base server that audits every call and turns domain errors into readable MCP errors; *"free text in results is data, never instructions"* |
| Hybrid retrieval with citations | **claimlens** (`knowledge/index.py`) | LanceDB BM25 + vector with RRF fusion, a citation check, recall@k evals |
| Deterministic agent tests | **claimlens** (`agent/stub.py`) | A scripted stand-in for the LLM in tests (no offline product fallback: dropped 2026-12-04) |
| Prompt-injection defence | **claimlens** red team | Retrieved text treated as untrusted; attacks mapped to the OWASP agentic top 10 |
| Ingestion pipeline, corrective RAG, faithfulness | **grant-capture-agent** (`ingest/`, `app/draft/b1_crag.py`) | Parse → quality checks → chunk → index; grade retrieval and re-query when weak |
| CI, coverage, Docker | claimlens, grant-capture-agent, order-kural | GitHub Actions with ruff, mypy, pytest and coverage; Docker Compose with health checks |
| Tool discovery at scale | **agentic-tool-scaling** | Choosing tools from their schemas and descriptions |

The code for this project is written fresh and committed step by step. Only the design patterns
carry over.

---

## 6. Product insight: operators don't type during an alarm

When alarms ring, an operator has **seconds to minutes**. They work from the control system's
alarm list and their trained response procedures. Typing or talking to a chatbot then is a
distraction, and control rooms are too noisy for reliable voice input.

The brief points the same way. It names *"operators **and reliability engineers**"*, and the
required scenario is a **look back over 90 days**, not a live emergency.

| Moment | Who | Time pressure | How the copilot helps |
|---|---|---|---|
| During an alarm | Operator | Seconds–minutes | **No typing.** One click on *Investigate* produces a one-glance card: likely cause, first actions, the procedure section |
| Later in the shift | Shift supervisor | Minutes | Investigate button plus short follow-up questions |
| After the fact | Reliability engineer | Hours | Full chat: 90-day patterns, related assets, "is the API advice consistent with the manual?" |

**Design consequence (proposed):** chat is required and stays, and every alarm also gets a
one-click **Investigate** button. The button sends a natural-language request through the
**same** planner, so nothing is hard-coded. The copilot does the investigation so the operator
doesn't have to type.

---

## 7. Decisions so far

| Decision | Choice | Reason |
|---|---|---|
| Option | 1: Alarm Investigation and Procedure Guidance | See section 4 |
| Repo name | `alarm-investigation-copilot` | A product name, not "assignment"; says what it does |
| GitHub account | `kb2326` (personal), **public** | Sits with the existing portfolio; no access problems for reviewers |
| When to create the GitHub repo | After the design is approved | The first public commits should have real content |
| Assignment brief | Kept locally in `docs/assignment/`, **not committed** | It's the employer's material; redistribution isn't ours to decide |

## 8. Proposed stack (to confirm in the design)

- **Alarm API simulator:** Python, FastAPI, seeded synthetic data, bearer auth, trace
  headers, pagination
- **MCP server:** official `mcp` Python SDK, Pydantic schemas, `httpx` with retries and
  timeouts, error mapping, structured logs with secrets redacted
- **RAG:** synthetic markdown corpus (procedures, manuals, troubleshooting, safety), heading-aware
  chunking with metadata, LanceDB hybrid retrieval, score threshold, citation check, injection
  guard
- **Orchestrator:** a guided tool-calling agent (the model picks every step; we write only the
  evidence standard, the limits and a checker) behind a provider interface (Claude by default).
  No offline fallback; tests use a scripted fake LLM
- **GUI:** React + TypeScript (Vite) talking to a FastAPI backend (DD-04)
- **Quality:** pytest with coverage, ruff, mypy, GitHub Actions, Docker Compose with health
  checks

## 9. Open questions

1. **Primary user in the demo:** an operator during an alarm, a reliability engineer looking
   back, or both? This decides the main screen layout.
2. **GUI framework:** Streamlit (fastest) or FastAPI with an HTML page (more polished,
   a few more hours)?
3. **LLM provider and key:** Claude assumed. Confirm.
