# GUI design (Plan 5): answer first, trace on demand

Date: 2026-12-05. Covers GUI-01..10, plus the GUI half of CLI-08, RAG-07, FLOW-01 and FLOW-03.
It replaces the three-column layout in the main spec §9.1. The main spec still holds for
everything else.

## 1. Intent

An operator clicks **Investigate** on an alarm and gets, within about 30 seconds, an answer
they can act on. The answer says what happened, the likely cause, what to do and which procedure
says so. Every claim links to its evidence. Engineers and evaluators can open the full tool
trace with one click and inspect every call, raw request and response.

**Why answer-first (decided with the user, 2026-12-05):**
- A live trace that is always open next to the answer adds cognitive load for an operator under
  stress. ISA-101 high-performance HMI practice shows only what the task needs, on calm neutral
  screens, and keeps colour for alarms.
- Current AI products (Claude, ChatGPT, Cursor) keep tool calls and reasoning one click away.
- Evidence builds trust when it is tied to the claim and easy to check, rather than streamed in
  bulk.

The research and sources are in `docs/research-notes.md` (GUI section).

## 2. Goals, non-goals, anti-goals

**Goals**
- One click from an alarm to a cited answer (the product framing in CLAUDE.md).
- Every rubric row: chat (GUI-01), alarm summary (GUI-02), structured causes and actions
  (GUI-03), document citations (GUI-04), an expandable trace with the discovery view (GUI-05),
  raw request and response (GUI-06), errors and retries (GUI-07), loading, error and empty
  states (GUI-08), configuration from the environment (GUI-09), and a responsive layout
  (GUI-10).
- The plan the agent states (CLI-08) is visible but quiet.
- It works for the demo video and for evaluators clicking around.

**Non-goals**
- Authentication, user accounts, saved history across restarts.
- Write actions (none exist; the backend's guard covers any future one).
- A dark theme or theme switch. One ISA-101-style neutral theme.
- Real-time alarm push. The alarm list refreshes on a timer and on demand.
- Charts beyond the small severity breakdown in the alarm summary.

**Anti-goals** (it fails even if it "works" if...)
- The trace or any moving element pulls the operator's eye while they read the answer.
- Meaning is carried by colour alone.
- A claim appears without a visible way to check its source.
- Anything suggests the copilot acts on the plant. It advises; the operator decides.
- System problems (a service down) look like process alarms.

## 3. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Answer first; the trace lives in a drawer, closed by default, opened by a **Trace** button or by any citation chip | One click to reach the trace; the operator's screen stays calm; citations become the bridge from claim to proof |
| B | Two modes (Operator 2-column / Engineer 3-column) with a toggle | Clear, but a new concept and two layouts to build and test |
| C | Keep 3 columns, quieter trace rows | Least work, but it does not remove the movement from the operator's eye line |

## 4. Layout

### 4.1 Wide (≥ 1280 px)

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ Alarm Investigation Copilot        ● MCP 12 tools  ● Documents ready  ● Claude    │
├──────────────────┬───────────────────────────────────────────────┬──────────────┤
│ ACTIVE ALARMS  ⟳ │  ▸ Plan: investigate recurring alarms (6 steps)│ TRACE DRAWER │
│ updated 10:42:05 │  Reading alarm history…  ▰▰▰▱▱  (step 3)       │ (closed by   │
│ ▲ CRITICAL       │ ┌ Answer ─────────────── complete ───────────┐ │  default;    │
│   BFP-102 Motor  │ │ What we saw … [E2][E4]                      │ │  pushes the  │
│   current high   │ │ Alarm summary  90 d · 47 alarms · top …     │ │  answer when │
│   [Investigate]  │ │ Likely causes                               │ │  open)       │
│ ◆ HIGH           │ │  1. Strainer fouling   high   [E4][D1]      │ │              │
│   BFP-101 …      │ │ Consequence … [D1]                          │ │              │
│   [Investigate]  │ │ Actions  Immediate · Short term · Follow-up │ │              │
│ …                │ │ ⚠ Conflict: API "monitor" vs procedure      │ │              │
│                  │ │   "inspect strainer" — procedure governs    │ │              │
│                  │ │ Procedures · Gaps            [Trace (7) ▸]  │ │              │
│                  │ └─────────────────────────────────────────────┘ │              │
│                  │ [ Ask a follow-up…                    ] [Send] │              │
└──────────────────┴───────────────────────────────────────────────┴──────────────┘
```

- **Header:** service status from `/api/health`: MCP reachable plus tool count, documents
  ready, LLM configured plus model. Each chip has an icon and a word. A problem reads
  "MCP unavailable", in neutral styling, never an alarm colour.
- **Left: alarm list** (`/api/alarms`, sorted by priority). Each row shows:
  - severity, as shape + word + colour;
  - asset id, alarm name, value against limit with its unit, and age;
  - an **Investigate** button.

  The list shows **active** alarms only, the backend's default view. Acknowledging is a write and
  out of scope, so a status column would always read "active" and is left out. *(Builder-check
  call.)*

  The list refreshes every 30 s and has a manual refresh button and a "updated hh:mm:ss" stamp.
  It shows a stale warning when a refresh fails while old data is still on screen.
- **Centre: the conversation** (GUI-01). Each user message is followed by its run: a quiet
  progress block while it runs, then the answer card. The follow-up input sits at the bottom.
- **Right: the trace drawer** (GUI-05/06/07), 440 px.
  - Closed by default. When open on wide screens it pushes the centre column; it does not cover it.
  - Its open or closed state is remembered per browser (localStorage).

### 4.2 Medium (768–1279 px)

- The alarm list collapses to a toggleable side sheet (button "Alarms (n)" in the header).
- The trace drawer overlays the answer, rather than pushing it.

### 4.3 Narrow (< 768 px)

- Two tabs: **Alarms** and **Investigation**.
- The trace opens as a full-screen sheet with a close button.
- Nothing scrolls sideways at 360 px. Raw JSON blocks scroll inside their own box.

## 5. The run: progress, then answer

### 5.1 While it runs (calm by design)
- **Plan line** (CLI-08): "▸ Plan: <intent> (n steps)", collapsed. Expands to the steps the
  agent stated.
- **One progress line:** the latest tool call in plain words, from a label map. For example,
  `list_alarms` → "Reading alarm history" and `search_procedures` → "Searching procedures".
  An unknown tool shows its own name. The line also shows a step count.
- There is no streaming list of calls in the centre. Retries appear as "retrying (2/3)" on the
  same line. A finished error leaves a small "1 step failed" note that links into the drawer.
- Screen readers hear the run start and the answer arrive (polite live region), not every
  step.

### 5.2 The answer card (GUI-03)

The order follows `AnswerCard`, the order an operator needs it:
1. **Status banner** when not complete:
   - partial: "Partial answer: some sources were unavailable", plus the gaps;
   - needs clarification: the question, with the input focused;
   - checker warnings: "Some items were removed because their evidence did not check out".
2. **What we saw** (text, with chips).
3. **Alarm summary** (GUI-02), from `alarm_summary`: the window, the total, a severity breakdown
   (text plus a small bar per severity, each bar labelled) and the top alarms with counts and
   last seen. It is hidden when null.
4. **Likely causes:** cause, confidence as a word (high / medium / low) with a 3-step meter,
   and chips.
5. **Consequence** with chips.
6. **Recommended actions**, grouped Immediate / Short term / Follow-up. Each has its basis tag
   (Procedure / API / Both) and chips.
7. **API vs procedure** (consistency):
   - a **conflict** row is the most prominent block after the actions: heavy border, ⚠ icon,
     the two texts side by side and "Procedure governs; the operator decides";
   - consistent and not-covered rows are plain.

   It uses ink and weight, not an alarm colour.
8. **Procedures:** doc id, title, section; clicking one opens the Sources tab at that document.
9. **Gaps.**
10. **Footer:** run status, duration and the **Trace (n)** button. *n* counts this run's steps,
    and the error badge counts this run's failed steps.

### 5.3 Citation chips (GUI-04, RAG-07)
- A chip is `[E3]` (tool result) or `[D1]` (document passage), rendered as a button.
- Hover or focus shows the citation label and excerpt:
  - `list_alarms(asset_id=BFP-101…)` for a tool result;
  - `MM-BFP-010 rev B, Inspection criteria` for a document passage.
- Click opens the drawer: E chips at the matching step, D chips at the matching passage in
  Sources. The target is highlighted and focused.
- A suspicious passage shows a warning tag ("flagged: possible injected instructions") wherever
  it appears.

## 6. The trace drawer (GUI-05/06/07)

**Scope:** the drawer covers the whole conversation, grouped by run (newest run first, earlier runs
collapsed). Evidence ids keep counting across a conversation, so a follow-up answer can cite E3
from an earlier run; that chip opens the earlier run's group at E3. The run-state reducer is
therefore keyed per conversation, holding a list of runs. *(Builder-check call.)*

Three tabs:
- **Steps:** one row per event of interest, in order:
  - tool calls: tool name, plain-words label, status icon + word, duration, retry badge
    (`⟳2`), evidence id;
  - model turns (latency, tokens);
  - checker results (passed / failed with issues).

  A row expands to:
  - **Request:** the arguments as formatted JSON;
  - **Response:** the result text the model saw (truncation noted);
  - **Raw upstream records** (GUI-06): the Alarm API calls behind the tool (status, attempts,
    request and response), from `upstream`;
  - a copy button per block.

  Errors and retries are visible on the row (GUI-07). The tab header counts steps and errors.
- **Sources:** every passage retrieved in this conversation, grouped by search:
  - for each search: the query, its filters, and a low-confidence note;
  - for each passage: D id, doc id, title, section, revision, score, excerpt and the
    suspicious flag.
- **Tools** (the discovery view): `/api/tools`. Every discovered tool with its source (MCP /
  RAG / agent), read-only flag, description and input schema (expandable). It shows the
  degraded message when MCP is down.

The drawer can be closed with Esc or its close button. Focus returns to whatever opened it.

## 7. States (GUI-08)

| Where | Loading | Empty | Error |
|---|---|---|---|
| Alarm list | skeleton rows | "No active alarms" | banner "Alarm list unavailable (MCP server down)" + Retry; stale data stays, marked stale |
| Run | plan + progress line | — | `error` event: message + **Retry** (re-sends the same message) |
| Chat API | — | first-visit hint: "Pick an alarm and press Investigate, or ask a question" | 503 llm_not_configured: "The copilot needs an LLM API key (LLM_API_KEY)"; 409: "Still answering the previous message"; network: "Backend unreachable" + Retry |
| Tools tab | spinner | "No tools discovered" | degraded message |
| Sources tab | — | "No documents retrieved in this conversation" | — |

A run that ends `partial` or `failed` always shows why. That comes from `gaps`, the `error`
event and `run_finished.status`.

## 8. Visual language

ISA-101 style: neutral, calm, colour kept for alarm states.
- **Background:** light neutral grey. **Panels:** a slightly lighter grey. **Text:** near
  black. Contrast is at least 4.5:1 for body text and 3:1 for large text and UI parts (WCAG 2.2
  AA).
- **Alarm severity**, with shape + word + colour (never colour alone):
  - critical: ▲ red;
  - high: ◆ orange;
  - medium: ■ yellow, with dark text.

  The Alarm API has exactly these three severities. *(Builder-check call: an earlier draft listed
  "low", which the API does not have.)*

  These colours appear **only** on alarm severity.
- **Interactive accent:** one dark blue-slate for buttons, links, chips and focus rings. Not an
  alarm colour.
- **Type:** the system UI sans stack (no web-font download in a control room), tabular numbers
  for values and times, and monospace only in JSON blocks. Body 15–16 px, nothing under 13 px.
- **Motion:** only the drawer slide (≤ 200 ms) and the progress bar. Both are off under
  `prefers-reduced-motion`. No pulsing or blinking (ISA-101 reserves blinking for unacknowledged
  alarms).
- **Icons:** inline SVG with text labels. No emoji in the product UI.
- **Targets and focus:** buttons at least 32 px tall on desktop and 44 px on touch widths; focus
  is always visible; everything works by keyboard.

## 9. Behaviour details

- **Investigate:** starts a **new conversation**, so the evidence ids start fresh. The message
  is "Investigate alarm <alarm_id>: <alarm_name> on <asset_id>" plus `alarm_id`. Follow-ups
  stay in that conversation. A "New investigation" button clears the centre.
- **One run at a time per conversation:** Send and Investigate are disabled while a run streams.
  The backend's 409 is the backstop.
- **Stream client:** `POST /api/conversations/{id}/messages` returns `text/event-stream`.
  EventSource cannot POST, so the GUI reads the stream with `fetch` and a small SSE parser, and
  builds run state with a reducer over the 11 event types. Leaving the page aborts the fetch;
  the backend then cancels the run.
- **Configuration (GUI-09):** the API base URL comes from a runtime `config.js`
  (`window.__APP_CONFIG__ = { apiBaseUrl: "" }`), so one built image works anywhere. An empty
  value means the same origin.
  - In development, Vite proxies `/api` to `GUI_BACKEND_URL` (default `http://localhost:8080`).
  - Plan 6's container writes `config.js` from `GUI_API_BASE_URL` at start.
  - Both variables go in `.env.example`.

### 9.1 Small backend changes this plan needs (builder-check calls)

- **Richer `retrieval` events.** Today `PassageBrief` carries only `d_id`, `chunk_id`, `title`,
  `score` and `suspicious`, which is too little for the Sources tab and for "click a procedure,
  open Sources at that document". Add `doc_id`, `section`, `revision` and a short `excerpt`
  (the same text the citation would show) to `PassageBrief`, fill them in the loop, test them,
  and regenerate the TypeScript types. This is an additive contract change; no existing field
  changes.
- **A test launcher for the browser tests.** A small test-only entry point starts the backend
  app with the fake tool sources and a scenario-aware scripted model: it picks its script from
  the user message (happy investigation, follow-up, tool error), so one server covers every
  Playwright case. The product itself still needs a real LLM key; this exists only in `tests/`.

## 10. Stack and testing (decided by the builder's standard; versions checked at plan time)

- Vite + React + TypeScript (strict), TanStack Query for REST, plain CSS modules with design
  tokens as CSS custom properties.
- Contract safety: TypeScript types for events and the answer card are generated from the
  Pydantic JSON Schemas in `connectors/contracts`. A test fails when the generated file is stale.
- **Tests (TDD):**
  - Vitest + Testing Library for components and the stream reducer;
  - a browser end-to-end test (Playwright) against the real backend app running with fake
    tool sources and a scripted model, so no API credit is spent. It covers: Investigate →
    progress → cited answer → chip opens the drawer at the step → raw request and response
    visible; an error state; narrow layout tabs;
  - an automated accessibility check (axe) on the main screens;
  - Playwright takes the screenshots for the PR and the README.
- Lint and format with ESLint and Prettier; `tsc --noEmit`; frontend tests wired into
  `make test` and CI (CI wiring itself is Plan 6 if it needs new services).

## 11. Constraints

- The GUI talks only to the backend (`/api/*`). It never calls the MCP server, the simulator or
  the retrieval service directly.
- No secrets in the frontend bundle or `config.js`.
- Live Claude runs cost credit: GUI work uses the scripted backend;
  any live check uses Sonnet and needs the user's yes.

## 12. Left to the builder
- Exact component boundaries, file names and the label map wording.
- Exact grey values and severity hex codes, within the contrast rules above.
- Whether the progress bar shows real steps (plan length) or an indeterminate bar when the plan
  has no steps.

## 13. Refinements made while building

- TypeScript is 6.0.3, not 7. typescript-eslint does not support 7 yet.
- Retries are only known when a call finishes. The drawer shows ⟳n, and the progress line does not show a live "retrying".
- Send and Investigate do nothing while a run is in flight. Only New investigation aborts.
- Citation chips are compact pills with an invisible 32 px (wide) or 44 px (narrow) hit area.
- On narrow screens, Investigate switches to the Investigation tab.
- The Steps header counts tool steps and errors across the whole conversation.
- The test launcher reports its model as "scripted (test)".
- Screenshots are regenerated only with `npm run shots`.
- The header "Trace (n)" toggle sets the saved drawer preference. Opening the drawer from a citation does not.
- Frontend tests run through `make frontend-test` and `make frontend-e2e` and the CI frontend job, not `make test`.
