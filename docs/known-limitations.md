# Known limitations and future improvements

This is what the project does not do, or does only in part. Each item says where it comes from.
Nothing here is hidden elsewhere: the tests and docs it points to show the current behaviour.

## Data and scope
- **Synthetic data.** The Alarm API is a local simulator with generated alarms
  (`apps/alarm-api-simulator`), and the 16 documents are written for this project
  (`rag/documents/README.md`). Response shapes beyond the fields the Postman collections read are
  our own design (`docs/api-integration.md`).
- **Read-only.** No tool writes to the Alarm API. The backend has a confirmation guard for any
  future write tool (SEC-06), but none exists to exercise it end to end.
- **Calculation endpoints are not tools.** The simulator serves `/calculation-code/*` for the
  Postman contract. The copilot does not use them, and generated calculation ids live in memory
  only.
- **One MCP server.** The brief allows a second MCP server or data source; this project builds one.
- **No real authentication.** A fixed demo token stands in for OAuth, and there are no user
  accounts. `.env.example` documents the variables, and the Compose file requires
  `MCP_SERVER_TOKEN` to be set.

## Retrieval (RAG)
- **Small corpus, one author.** The same author wrote the documents and the evaluation queries.
  The scores in `docs/rag-design.md` show the pipeline works. They do not predict results on
  thousands of real documents.
- **Thresholds have thin margins.** The relevance cut-offs sit in gaps of about 0.06 in cosine
  distance. On a held-out set of 12 unsupported questions, 10 were flagged and 2 near-domain ones
  were not. Thresholds cannot tell "related but unsupported" from "answered", so the checker
  requires every claim to cite a passage and never treats `low_confidence: false` as proof.
- **No reranker by default.** A cross-encoder was measured and was slower and slightly worse on
  this corpus. It is available with `RAG_RERANKER=cross-encoder`.
- **Markdown only.** No PDF or layout parsing. The contextual headers come from metadata, not an
  LLM.
- **Ingestion has no cross-process lock.** Run one ingestion at a time. Builds are atomic, so a
  crash leaves the previous index usable (`docs/rag-design.md`).
- **The retrieval service has no auth.** It is internal: localhost or the Compose network.
- **Deferred minor items** from the review of the retrieval service: a first-request race on
  model load, queries not NFKC-normalised, non-ASCII trace ids echoed as mojibake, the asset
  boost uses a substring match.

## Agent and safety
- **The checker verifies structure and evidence, not reasoning.** It makes sure every cause and
  action cites something retrieved, and that failures are reported. Whether the reasoning is
  right is covered by the live evaluation and human review (`docs/evidence/`).
- **Prompt-injection defence is layered, not absolute.** Phrase matching misses new wordings. The
  other layers (trust wrapping, playbook rule, checker, GUI flag, read-only tools) are in
  `docs/rag-design.md`.
- **MCP tool results are not wrapped as untrusted** the way document text is. The hard rule
  covers documents. Wrapping tool results would be extra defence in depth.
- **Live results vary between runs.** The live evaluation scores structure (checker passed,
  citations resolve, the expected tools used, the conflict flagged), not wording.
  `make test-live` needs an LLM key, so it is outside the normal test run and CI.
- **Requests to Claude are not streamed**, and a refusal ends the run as partial.
- **Conversations live in memory** with no eviction, and are lost on restart.

## GUI
- **Retries show after the fact.** The drawer shows `⟳n` once a tool call finishes. The progress
  line does not say "retrying" while it happens.
- **The citation tooltip cannot be dismissed with Esc** (WCAG 1.4.13 asks for it).
- **No live alarm push.** The alarm list refreshes on a timer and on demand.
- **Browser tests use a scripted model.** A live-Claude browser run is covered only by the demo
  recording.

## Simulator
- **Deferred minor items** from its review: non-UTF-8 header bytes give a bare 500, duplicate
  `group_by` values are not removed, the calculation store has no size cap, unknown `SIM_FAULTS`
  names are not rejected.
- **MCP server minor items:** id patterns accept non-ASCII digits, the HTTP client is not closed on
  shutdown, and with duplicate `Authorization` headers the last one wins.

## Dependencies
Dependency risk is checked in CI, not by hand: `pip-audit` (Python), `npm audit` (the GUI) and
`gitleaks` (secrets) run in CI (`.github/workflows/ci.yml`). The security job passed in
[CI run 47504007062](https://github.com/kb2326/alarm-investigation-copilot/actions/runs/47504007062).
New advisories can appear at any time, so the CI result,
not this page, is the current answer.

## Future improvements
- LLM-generated contextual headers, a stronger or domain-tuned embedding model, query rewriting,
  and a reranker re-measured on a larger library.
- PDF ingestion with layout detection, per-document access control, and a managed vector
  database for a large library.
- A second MCP server or data source (for example work orders), and write tools behind the
  existing confirmation guard.
- Durable conversation storage and real authentication (OAuth).
- Streaming answers, and a live "retrying" state in the progress line.
- Wrapping MCP tool results as untrusted data.
