# BSAA — Project Status

> Living status doc for follow-up. Last updated: **2026-12-19**.

## Current phase

**Phase 0 skeleton (SDD v0.4) + Phase 1 knowledge baseline.** Mock agent, interface-agnostic
service layer, CLI (`bsaa` / `main.py`) and FastAPI skeleton (`/health`, `/turns`, `/pending`,
resume, approval) are implemented; no real LLM/LangGraph yet.

Knowledge layer started: `scripts/ingest_docs.py` turns the guide PDF into **ChromaDB only**
(`.chroma/`, collection `protocolos_escolares`), following the reference repo modules
`ingest.py` / `chunking.py` / `embeddings.py` / `store.py`. The PDF yields 187 sections with
heading-slug IDs (`guia-escolar/v1.md#<seccion>`), parsed with PyMuPDF layout extraction, chunked
with 400-token sections retained in metadata, and embedded with Gemini (`BSAA_GEMINI_API_KEY`) or
a deterministic `fake` embedder for offline tests. `scripts/eval_retrieval.py` queries ChromaDB
against the golden: **hit@1 84%, hit@3 96%, hit@5 100%, MRR@5 0.901** on the 25 RAG cases. The
`.chroma/` index is committed for the MVP, so deployment only needs the Gemini key for query
embeddings. `.cache/` stays out of git since licensing is undecided.

Interfaces: the `bsaa` CLI is the development and review surface; FastAPI + `/health` + protected
public URL is the final slice of **A** (this project's scope and the certification deliverable).

Agent design settled: **config A** (one LangGraph agent, 4 tools, approval-gated writes) is the MVP;
version verifier (A′) and supervisor team (B) are documented upgrades with golden-gated adoption
criteria. See `docs/SDD.md` §4.3 and `README.md` §2/§4.

## What we are solving

Basic-school teachers in Mexico's public education system must apply protocols from extensive internal
operational manuals ("manuales operativos") that update randomly n times per year — nobody knows the
latest version, causing unhandled situations.

Agent mission:
1. Answer protocol questions from internal docs, with citations, version-aware (RAG).
2. Record warning incidents (harm to child, illegal situations, teacher misconduct) w/ approval + escalation.
3. Maintain bitácora / long-term memory (longitudinal tracking of evolving conflicts), and fetch its
   entries for a date window (`get_bitacora`, read-only, no summary, no model call).
4. Support repetitive attendance handling.

Measured pain (user figures): ~15 min/day of handwriting, ~2 h per antecedent lookup, ~1 lookup per
week at school level (~38 per ciclo across 18 groups). The MVP shortens only the lookup with a known
window; keyword search and any writing saving are post-MVP / school-level decisions. See README §3.1.

## Docs in repo

- `docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md` — text version of requirements PDF.
- `docs/SDD.md` — Software Design Document v0.4 (draft); §9 is the reference implementation rule
  (use the guide repo as a hard guide for structure/conventions, never its domain).
- `README.md` — what we solve + requirements alignment.
- `data/golden/` — golden set v1 (30 cases) and its format.
- `docs/REFERENCES.md` — local class repo and course library (not vendored).
- `Guia-de-Intervencion-para-Situaciones-de-Emergencia-Crisis.pdf` — candidate corpus document (276 pp.;
  source/licensing to be decided before it is used for RAG).
- `src/bsaa/knowledge/` (`ingest.py`, `chunking.py`, `embeddings.py`, `store.py`) +
  `scripts/{ingest_docs,eval_retrieval}.py` — PDF ingestion directly to ChromaDB, embeddings,
  section-aware chunking and vector retrieval evaluation. No other corpus artifacts are written.

## Requirements alignment (bootcamp mandatory)

| Area | Status |
|---|---|
| Problem & design | ✅ Strong; agent design documented (SDD §4.3) |
| Agent & tools | 🟡 Designed (4 tools), not implemented |
| Orchestration | 🟡 Designed (`decide ⇄ act`, `interrupt`, resume), not implemented |
| Knowledge (RAG + citations) | 🟡 ChromaDB-only ingest + section metadata + vector store ready; version policy and retrieval comparison pending |
| Evaluation | 🟡 Golden v1 (30 cases: 24 RAG, 1 write, 5 out-of-scope); Chroma retrieval eval script ready; full agent harness pending |
| Core LLM / Reliability / Production / Engineering | ❌ Not started |

Optional fits: long-term memory w/ consolidation, CI.

## Candidate tool plan (MVP)

1. `consultar_protocolo` — read-only RAG tool (citations + version).
2. `registrar_incidente` — write, idempotent, approval-gated.
3. `registrar_bitacora` — write, idempotent, approval-gated.
4. `get_bitacora` — read-only fetch of the entries in a date window (`desde` required, `hasta` → now).
   Shortens the ~2 h lookup when the window is known; the summary and the search layer are post-MVP
   and consume this fetch.
5. Later: `registrar_asistencia`, bitácora summary, keyword/semantic search, director-facing reports.

Read tools skip `interrupt()`; approval applies to writes only. The digital entry is an index to the
handwritten log, not the record.

## Stakeholder

- **Primary:** the project owner's wife — a public-school teacher (the main user).
- She has **many contacts who are also basic-school teachers** — potential pilot users, feedback
  source, and golden-case testers.

## Next steps

- [x] Phase 0 skeleton: dependencies with `uv`, `main.py` + CLI (`run|resume|approve|list-pending|api`),
  FastAPI `/health` and protected endpoints, mock `AgentService`, offline tests.
- [x] Knowledge baseline: `ingest_docs.py` (PyMuPDF layout-aware sections → ChromaDB only),
  reference-style `ingest`/`chunking`/`embeddings`/`store` modules, Gemini + fake embedders,
  retrieval eval script (`pymupdf`, `chromadb`, `google-genai`).

0. Follow the guide repo conventions (SDD §9 / `docs/REFERENCES.md`) for any new module, prompt,
   prompt version, tool contract, eval script, golden entry and test.

1. ChromaDB vector baseline established (hit@1 84%, hit@3 96%, hit@5 100%, MRR@5 0.901); next,
   compare vector vs hybrid/rerank on the golden before wiring `consultar_protocolo`.
2. Decide the corpus licensing and versioning model (the core unsolved problem): how updates are
   ingested/activated while citations keep document version.
3. Compare vector vs hybrid/rerank configurations on the golden before wiring `consultar_protocolo`.
4. Draft Pydantic tool contracts (including `get_bitacora` over a bitácora store), the LLM client
   skeleton, and replace `MockAgentService` with the LangGraph agent.
5. Deploy the `/health` skeleton early, so account/Docker/platform issues surface while classes are
   still running. It also answers whether the platform offers a persistent disk, which the SQLite
   checkpointer and the bitácora store both need (SDD §4.7).

## Open questions

- Corpus licensing for the guide PDF and versioning/activation strategy (core problem).
- Refusal / escalation policy.
- Incident severity taxonomy.
- Handwriting OCR for attendance.
- How much handwritten history gets digitized: the bitácora fetch only sees entries registered
  through the agent, and the log is currently paper-only.
- Search shape (keyword vs semantic) and whether a printed log can replace handwriting at a school.
- Bitácora store: SQLite expected, alongside the SQLite checkpointer; pending confirmation that the
  deploy platform provides a persistent disk (TODO, SDD §4.7).
