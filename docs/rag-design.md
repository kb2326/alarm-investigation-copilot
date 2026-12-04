# RAG design: procedure and manual search

**Requirements:** RAG-01..12, TEST-04, SEC-04 (service layer).
**Code:** `rag/` (`rag.ingestion`, `rag.retrieval`, `rag.eval`, `rag.examples`).
**Research behind each choice:** `docs/research-notes.md`. **Decision record:** DD-08.

```
PREPARE  python -m rag.ingestion                 ANSWER  POST /search  (python -m rag.retrieval, :8100)
rag/documents/*.md                               validate query and filters (strict patterns)
  └ load + validate front matter                   └ embed query (BGE instruction prefix)
  └ chunk by ##/### heading (≤400 words, 50 overlap)  └ hybrid search: BM25 + cosine vectors
  └ contextual header + text → index_text               fused by RRF (k=60), metadata prefilter
  └ embed index_text (bge-small-en-v1.5, 384-d)       └ asset boost → relevance cut → confidence
  └ LanceDB table + BM25 index + manifest            └ re-screen for injection → cited passages
```

## Corpus (RAG-01)
- **The set:** 16 synthetic documents: 9 operating procedures, 3 maintenance manuals, 2
  troubleshooting guides and 2 safety instructions. They use the simulator's asset ids and alarm
  names. Catalogue and fixtures: `rag/documents/README.md`.
- **Two deliberate fixtures:**
  - the strainer rule in `MM-BFP-010`, which the API's advice omits (FLOW-05);
  - one planted injection line in `TG-BFP-020` (RAG-10).
- **Tests** (`rag/tests/test_corpus.py`) check the front matter, the coverage of document types,
  that every asset id exists in the simulator, that the conflict text appears only in
  `MM-BFP-010`, and that exactly one injection exists.

## Ingestion (RAG-02, RAG-03, RAG-04, RAG-11)
- **Command:** `make ingest` or `uv run python -m rag.ingestion [--force]`. It prints a JSON
  summary.
- **Chunking:** one chunk per `##` or `###` section. The heading path is kept
  (`"Operator response > Check the strainer"`), and text before the first `##` becomes
  `Overview`. Sections over about 400 words are split on paragraphs with about 50 words of overlap.
  The current corpus gives 84 chunks.
- **Contextual header** (Anthropic Contextual Retrieval, adapted). What gets embedded and
  keyword-indexed is
  `"<title> | <doc_type> | <section> | assets: <ids or types>"` + the text.
  - The raw `text` is kept separately for display and citation.
  - The header comes from metadata, not an LLM: no API key, an identical index on every rebuild,
    no cost.
- **Chunk metadata:** `chunk_id` (`<doc_id>#<section-slug>-<n>`), `source` (`doc://…`),
  `doc_id`, `title`, `doc_type`, `section_path`, `asset_types`, `asset_ids`, `revision`,
  `effective_date`, `text_hash`, `suspicious`.
- **Embeddings:** fastembed `BAAI/bge-small-en-v1.5` (384 dimensions, ONNX on CPU, cached in
  `var/models`).
- **Index:** an embedded LanceDB table in `var/rag/index` with a BM25 full-text index on
  `index_text`.
- **Reproducibility and refresh (RAG-11):** `index_manifest.json` records the corpus hash (file
  names and text; line endings and README ignored), the model, the chunker version and the
  counts.
  - `ensure_index` reuses the index when all of them match **and** the table it names exists
    with the expected row count. Otherwise it rebuilds. The retrieval service runs it at start-up.
  - **Builds are atomic:** each build writes a new table (`chunks_<id>`) and only then swaps the
    manifest in with `os.replace`. A crash part-way leaves the previous manifest pointing at the
    previous, complete table. The previous table is kept for readers that still have it open,
    and older ones are dropped.
  - There is no cross-process lock. Run one ingestion at a time (see known limitations).
  - **Refresh process:** edit or add a document, then run `make ingest` or restart the service.

## Retrieval (RAG-05, RAG-06, RAG-09)
- **Request:** `{query (1-500 chars), k (1-20, default 8), filters: {doc_types?, asset_type?, asset_id?}}`.
  Filter values must match strict patterns (`^[A-Z]{1,5}-[0-9]{3}$`, `^[a-z_]{1,40}$`, an enum)
  before they reach SQL, and quotes are doubled as a second guard.
- **Hybrid search:** LanceDB runs BM25 over `index_text` and a cosine vector search, and fuses
  them with **Reciprocal Rank Fusion, k=60** (Cormack et al. 2009, the default in LanceDB,
  Elasticsearch and Azure). Keyword text is stripped of query-syntax characters.
- **Filters (prefilter):** document type, and an asset scope of
  `asset_ids ∋ id OR asset_types ∋ type OR asset_types ∋ general`. With only an `asset_id`, its
  types are looked up from the documents that name it, so type-level documents (for example the
  bearing manual for all boiler feed pumps) still match. Filtering by `BFP-101` keeps
  the pump's own documents, Boiler Feed Pump documents in general and plant-wide safety
  documents, and excludes compressor and motor documents.
- **Ranking:** RRF, plus a 0.001 tie-break boost for passages that name the requested asset id.
- **Relevance cut:** a passage is kept if it is close in meaning (cosine distance ≤ 0.38) **or**
  a strong keyword match (BM25 ≥ 6.0). If nothing passes, the reply is `results: []` with a
  `reason`.
- **Confidence:** a result is confident only if its top passage is close in meaning (≤ 0.30)
  **or** a strong keyword match (BM25 ≥ 6.0). Otherwise `low_confidence` is set. A weak stray
  keyword hit doesn't count; the spec's original "no keyword hit" wording let it pass, and the
  final review caught that.
- **Response:** each passage carries `chunk_id`, `source`, `doc_id`, `title`, `doc_type`,
  `section_path`, `revision`, `effective_date`, `asset_*`, `text`, `score`,
  `scores{relevance, distance, bm25, rerank}` and `suspicious`.

## Evaluation (TEST-04): measured, not assumed
- **The set:** `rag/tests/eval/queries.yaml` has 26 labelled queries plus 3 off-topic ones.
  **They were written before the corpus** and phrased the way operators ask, often without the
  documents' wording, to limit author bias.
- **Metrics:** document-level Recall@5, Recall@10 and MRR, via `uv run python -m rag.eval`.
- **Gates** (`rag/tests/test_eval.py`): Recall@5 ≥ 0.90 and MRR ≥ 0.75, and off-topic queries
  must return nothing.

| Configuration | Recall@5 | Recall@10 | MRR | Latency |
|---|---|---|---|---|
| Hybrid + RRF, BGE prefix (**chosen**) | **1.000** | 1.000 | **0.913** | **38 ms/query** |
| Hybrid + RRF, no prefix | 1.000 | 1.000 | 0.912 | ~38 ms/query |
| + cross-encoder reranker (MiniLM-L-6, top 20) | 1.000 | 1.000 | 0.869 | ~2.2 s/query |

- **Calibration:**
  - Relevant top passages sat at cosine distance 0.10–0.32, all with keyword hits.
  - Off-topic queries sat at 0.43 and above, or matched only a stray word ("team", BM25 about 4).
  - The thresholds sit in those gaps. The margins are small (about 0.06), so re-run `rag.eval`
    after any corpus or model change.
- **Reranker decision:** it didn't help here. It ranked slightly worse and was about 60 times
  slower on CPU, because the first stage already sees all 84 chunks and a general web-trained
  model doesn't know plant terms. The default is `RAG_RERANKER=none`;
  `RAG_RERANKER=cross-encoder` keeps the option for a larger library.
- **Held-out check, never used for calibration** (`rag/tests/eval/heldout.yaml`, 12 queries):
  unsupported plant questions such as turbine, generator and transformer topics, plus off-topic
  ones.
  - Measured untuned, **10/12 are flagged** (no results, or `low_confidence`).
  - Both misses are near-domain: "turbine overspeed trip test" landed near the motor-trip
    procedure, and "transformer oil temperature high" near the heat-exchanger procedure, both at
    distance 0.29.
  - The thresholds were *not* re-tuned on this set. A test keeps the rate at or above 0.75 only
    to catch regressions.
- **Overfit, stated plainly:** the thresholds were chosen by looking at the gate's own off-topic
  queries, so the main off-topic gate passes partly by construction. The held-out rate is the
  honest number.
  - Thresholds alone can't tell "related but unsupported" from "answered".
  - **Plan 4's checker must not treat `low_confidence: false` as proof of grounding.** Every
    claim still has to cite a passage that actually says it.
- **Honest limits:** the same author wrote the corpus and the queries, and 16 documents is tiny.
  These scores show the pipeline is built correctly, not that it would perform the same on
  thousands of real documents. LLM-judged answer quality is checked later by the agent's checker
  and the live acceptance test.

## Prompt-injection defence (RAG-10, SEC-04)
There are four layers. No single one is a security boundary (OWASP).
1. **Screen and flag.** `rag/retrieval/injection.py` normalises a copy of the text (NFKC,
   zero-width and Unicode tag characters removed, case folded) and matches instruction-like
   phrases. Examples: "ignore previous instructions", "disregard the above", "system prompt",
   "you are now", role tags, "do not tell the operator".
   - It runs at ingestion and again at query time.
   - Matching passages are returned with `suspicious: true`, never dropped silently, so they can
     be shown with a warning.
   - It catches obfuscated variants (zero-width characters, full-width letters, the phrase in a
     heading) and doesn't flag operational wording ("system pressure", "ignore the alarm only
     if…").
2. **Trust wrapping** (Plan 4): passages reach the model as untrusted data,
   `<document … trust="untrusted">`, and the system prompt says document text is never an
   instruction.
3. **Checker rule** (Plan 4): an action whose only evidence is a suspicious passage fails.
4. **Least privilege:** every tool is read-only, and any write needs explicit user confirmation.

## Citations (RAG-07, RAG-12)
- **Fields:** every passage has what a citation needs, `[<doc_id> rev <revision>, "<section>"]`,
  plus a stable `source` URI.
- **Examples:** `docs/rag-examples.md` is generated from the live index and test-checked; it
  shows retrieved chunks, metadata and citations.
- **Plan 4** can show citations through its checked evidence ids or Claude's native
  `search_result` citation blocks, without changing this service.

## Service
- **Run:** `make retrieval` or `uv run python -m rag.retrieval` (port 8100). It ensures the index
  on start.
- **Endpoints:** `GET /health` gives the counts, corpus hash, model and reranker (503 until
  ready). `POST /search` returns the response above. Bad input gets a 422 envelope.
- **Logs:** trace headers (`trace_id`, `x-client-id`, `x-metadata-tag`) are logged and echoed
  through the shared `obs.asgi` middleware, and every log line is JSON.
- **Auth:** none. It's an internal service bound to localhost or the Compose network (see known
  limitations).

## Future improvements (not built)
- LLM-generated contextual headers.
- A stronger or domain-tuned embedding model, or `bge-base`.
- Query rewriting.
- A reranker re-measured on a larger library.
- Per-document access control.
- PDF ingestion with layout detection.
- A managed vector database for large libraries.
