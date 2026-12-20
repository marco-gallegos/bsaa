# BSAA — Basic School Assistant AI

Final project of the **Bootcamp AI Engineer con Python — 2ª Edición** (lineamientos: Agentes de IA en
Producción).

> **Fun fact:** "BSAA" echoes the **BSAA** (Bioterrorism Security Assessment Alliance) from the
> *Resident Evil* games — a nod to the survival/assistant theme. Here it stands for **Basic School
> Assistant AI**.

**Status:** Phase 0 skeleton — interfaces and service layer in place with a **mock agent**; the
LangGraph agent, tools and evaluations are next. The knowledge layer ingests the guide PDF into a
**ChromaDB-only** vector index, following the reference repo's `knowledge/` module layout. Design:
SDD v0.4.
**Dates:** last class 2026-12-18 · delivery deadline 2027-01-29.

## 1. Problem and user

**User:** basic-school teachers in Mexico's public education system. The primary user is a teacher
(the project owner's wife); her teacher contacts are pilot users and golden-case testers.

**Problem:** teachers must apply protocols from extensive internal operational manuals ("manuales
operativos") that are updated randomly several times per year, and nobody knows which version is in
force. A new version propagates through a slow, 1-to-1 chain:

1. **SEP** emits the new version.
2. The **Secretario de Educación** informs mid-level management.
3. Management informs **school directors**.
4. Directors inform **every teacher**.

An update can take ~**3 weeks** just to reach schools, and **no one verifies that the teacher read
it**. Teachers therefore answer from an outdated mental model, and classroom situations go unhandled.

**What the agent does (MVP):**

1. Answers protocol questions from the internal manuals, **with citation and document version**
   (RAG), handling version drift.
2. Records warning incidents (harm to a child, illegal situations, teacher misconduct) through a
   structured flow with **human approval and escalation**.
3. Keeps a **bitácora** (logbook) for long-term evidence and longitudinal tracking of evolving
   situations, and fetches its entries for a date window (read-only, no summary).
4. *(Deferred from MVP)* attendance from handwritten notebooks.

## 2. Why an agent — and why not "just a RAG"

The proposal was reviewed in class 12 (2026-11-27); the main comment was that it read as *"solo un
RAG"* and that the agent design had to be justified. This section is the answer; the full reasoning
is in [`docs/SDD.md` §4.3](docs/SDD.md#43-agent-design-decision--one-agent-not-a-bare-tool-call-not-a-team).

| Autonomy level | What it is | BSAA |
|---|---|---|
| 1. Single call | one prompt, one answer | — |
| 2. Fixed pipeline | retrieve → answer, no decisions | covers the protocol-question path alone |
| 3. Router | one classifier pass to pick a source | post-MVP (source router is an optional feature) |
| 4. Bounded tool loop | model picks the tool and when to stop, under a budget | **MVP** |
| 5. Agent (graph) | level 4 wrapped in durable state, checkpointing, pause/resume | **MVP** (graph is a mandatory requirement) |

- **Not just a tool call.** The deliverable requires a LangGraph graph with checkpointing, a
  demonstrable resume, and human approval before every write. A bare tool call cannot pause for
  hours, cannot resume from the last completed step, and cannot record who approved what. Writes here
  are irreversible and sensitive (incidents involving minors).
- **One agent, not a team.** A team buys independent work, least privilege and a clean-context
  reviewer. BSAA has one user and one task at a time, and the tool layer already enforces scope;
  splitting protocols (read) from cases (write) changes *data scope*, not *privilege architecture*.
  A supervisor costs ~+1 call per turn and ~3× tokens.

## 3. MVP architecture

Two interfaces, one core: a **CLI for development** and the **HTTP API for production**. Both are thin
adapters over the same graph, so they cannot drift apart.

```
Development (primary)                  Production (delivery)
  bsaa CLI                               FastAPI  /health · protected URL
      │                                      │  authenticated session → user_id 
      └──────────────────┬───────────────────┘
                         ▼
       Agent core (interface-agnostic): run_turn · resume · approve
                         ▼
LangGraph   start → decide ⇄ act → end          (SQLite checkpointer, thread_id per teacher)
                       │        │
                       │        ├─ consultar_protocolo   read-only · shared corpus · citation + version
                       │        ├─ get_bitacora          read-only · per teacher · fetch entries by date
                       │        ├─ registrar_incidente   write · per teacher · idempotent
                       │        └─ registrar_bitacora    write · per teacher · idempotent
                       │
                       │  both writes: interrupt() → human approval → execute → audit log
                       ▼
        Versioned corpus: manuales operativos (source, section, version/date)
```

- **CLI (`bsaa`)** — primary interface during development and the review surface: `bsaa run`,
  `bsaa resume`, `bsaa approve`, `bsaa list-pending`, `bsaa eval`. The rubric's two demo commands
  (*resume* and *approve*) are CLI commands, so a reviewer can exercise them on a clean machine
  without Docker.
- **FastAPI + `/health` + protected URL** — production interface, shipped as the **final slice of A**
  (deployment is mandatory for certification). Same core, same checkpointer: a run started in the CLI
  can be approved from the API and vice versa.

**Tools (Pydantic contracts, 4 tools, ≥1 idempotent write):**

| Tool | Access | Scope | Notes |
|---|---|---|---|
| `consultar_protocolo` | read-only | shared | answer + citation + document version |
| `get_bitacora` | read-only | per teacher | fetch entries in a date window; no summary, no model call |
| `registrar_incidente` | write | per teacher | approval-gated, idempotent `(user_id, idempotency_key)` |
| `registrar_bitacora` | write | per teacher | approval-gated, idempotent |

Read tools return data and skip `interrupt()`; only writes are approval-gated. The two writes are
independent: a bitácora entry does not require an incident, and a case may have either, both or
neither. `user_id` comes from the interface, never from LLM arguments: the API maps the token to a
teacher, the CLI takes it from local config (`BSAA_USER_ID`). `thread_id` isolates checkpoints; it is
**not** an authorization boundary — the tool layer is.

### 3.1 Why fetching the bitácora saves a teacher time

The log is written **every school day** — about **15 minutes** of writing — and stays valid for the
**six annual periods** of basic education. Reading it back is the expensive part: a teacher or director
hunting for antecedents ("pelea", "Juan Pérez", "citamos a la mamá") spends **~2 hours** reading, and
at school level that happens **about twice every two weeks** — ~38 lookups per ciclo across 18 groups
(6 grades × 3).

`get_bitacora` fetches the entries of a **date window**: `desde` required, `hasta` defaults to now.
Read-only, no aggregation, no model call, zero tokens. A summary and a search layer are post-MVP; this
is the base they will consume.

| Lookup | Window | Today (measured) | With `get_bitacora`* |
|---|---|---|---|
| 6th grader, ciclo 1 → 6 | ~1,140 entries | ~2 h | ~2 h — no saving, the window is the whole file |
| An event in the current ciclo | ~190 entries | ~2 h | ~20 min |
| The week of the event | ~5 entries | ~2 h | under a minute |

\* **The 2 h is the user's measurement; only the scaling is assumed.** The tool fetches, but the
entries still have to be read, so cost is taken as proportional to entries read:
`2 h × entries in the window / 1,140`, with ~1,140 = 6 ciclos × ~190 school days. At ~38 lookups per
ciclo, the school-wide total goes from **~76 h** to **~13 h** with ciclo-sized windows, or **~20 min**
with week-sized windows. Fetching notebooks and printing are excluded, so the savings are understated.

**What this does not fix.** There is no summary yet: the response is the raw entries, ordered by date,
so interpretation is still manual. Keyword search ("pelea", a name) is post-MVP: the fetch only
narrows when the window is known, and entries are free text with no student or topic field, so nothing
is searched by term. The ~2 h lookup stays ~2 h for the unknown-window case until summary/search ship.

**Writing is not reduced by this agent.** The physical log remains the record, so the 15 min/day stay.
The digital entry is an **index to that log, not the record**, and the index is filled through
`registrar_bitacora` from whichever interface calls the API (a separate frontend lives outside this
repo). A writing-time saving only exists if the school accepts a printed log, and that is a
system-level question, not a claim of this agent.

**What it must never do:** the tool returns entries; the agent does not add facts or fabricate a
summary on top.

## 4. Design configurations

| Config | What it is | Status |
|---|---|---|
| **0** | RAG only: one-shot retrieve → answer, no graph | baseline only; rejected as a deliverable (fails *Orquestación*) |
| **A** | Graph, one agent, four tools, CLI + production API | **MVP — this project's scope and the certification deliverable** |
| **A′** | A + verification step (document vigencia + answer grounding) | real-world upgrade, first candidate |
| **B** | Supervisor + read-only specialist + write specialist | real-world upgrade, documented not built |

This is a real product delivered in stages. A′ and B are documented upgrade paths with explicit
adoption criteria, not features silently dropped:

- **A′** enters when golden accuracy on version-drift cases falls below target. It adds one call per
  protocol answer, is checkpointed **before** the answer or write, and may only re-retrieve or refuse.
- **B** enters only if a golden *quality* metric improves with separated contexts. Cost or latency
  improvement never justifies it — the lineamientos do not count them as quality metrics.
- Either can be pulled into the MVP before 2027-01-29 if the golden says so.

**Metrics per configuration:** quality = accuracy (LLM-as-judge), citation correctness, tool-hit;
operations = p50/p95 latency, USD per conversation at list price, tokens.

## 5. How this matches the project requirements

Source of truth: [`docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md)

| Requirement | How BSAA covers it | Status |
|---|---|---|
| Problem & design (10) | Clear user + problem; agent justified against tool call and team (§2) | ✅ |
| Core LLM (retries/fallback, prompt versioning, Pydantic, cost/latency logs) | Shared foundation, reused | ❌ Not started |
| Agent & tools (≥3 tools, ≥1 idempotent write, max steps/stop reason) | 4 tools (§3): 2 read, 2 writes; budget + stop reason in the graph | 🟡 Designed |
| Knowledge (RAG + citations, strategy chosen with a golden number) | Guide PDF ingested directly into ChromaDB with section metadata (`guia-escolar/v1.md#<seccion>`); version policy and retrieval comparison pending | 🟡 Chroma index ready, version policy open |
| Orchestration (LangGraph + checkpointing, approval before writes) | `decide ⇄ act`, `interrupt()`, resume, approval log | 🟡 Designed |
| Evaluation (golden 30+, metrics, ≥2 configs, failure analysis) | Golden v1 written (30 cases: 24 RAG via `consultar_protocolo`, 1 write, 5 out-of-scope); Chroma retrieval eval script ready; full agent metrics/configs pending | 🟡 In progress |
| Reliability (≥20 offline tests, fake provider, injection tests, p50/p95 ≥90 samples) | Planned for Phase 3 | ❌ Not started |
| Production (`/health`, Dockerfile, protected public URL, approval) | Final slice of A: FastAPI wrapper over the same core | ❌ Not started |
| Engineering & docs (README reproducible, decisions with reasons) | This README + SDD | 🟡 In progress |

Optional features chosen for distinction: long-term memory with consolidation (bitácora) and CI on
GitHub Actions — two optionals, at least one beyond the video/web UI. Multi-agent (config B) is the
only architecture optional, and it counts only if a golden *quality* metric improves over one agent.
The A′ verifier is design work, not an optional feature.

## 6. Since the last review (class 12, 2026-11-27)

| Teacher's point | Where it is answered |
|---|---|
| *"Esto solo es un RAG"* → show the agent design | §2 autonomy levels + §3 graph |
| *"Valorar si un agente es suficiente o solamente una tool call"* | §2, first bullet |
| *"No necesariamente tiene que ser multiagente; si un agente te sirve, basta"* | §2, second bullet + §4 config A |
| *"Que esté justificado en una tabla: costos, latencia, precisión"* | §4 configs and metrics plan |
| *"Puedes tener algún otro proceso independiente"* | §4, A′ (verifier) with its adoption criterion |

The agent design is now documented in [`docs/SDD.md` §4.3](docs/SDD.md#43-agent-design-decision--one-agent-not-a-bare-tool-call-not-a-team).
The MVP is **A**; anything more agentic is an upgrade gated by a golden number.

## 7. Status and next steps

**Phase:** Phase 0 skeleton (mock agent, CLI + API) → Phase 1 (knowledge/corpus begun).

The skeleton is runnable now:

```bash
uv sync
cp .env.example .env        # ajusta BSAA_API_TOKEN si expones el API
uv run main.py run "¿Qué hago ante una insolación?"
uv run main.py list-pending
uv run main.py api --reload # API en http://127.0.0.1:8000/docs
```

### Knowledge layer (ChromaDB)

The guide PDF is ingested into a persistent **ChromaDB** collection
(`protocolos_escolares`, path `.chroma/`) following the reference repo's structure
(`ingest.py`, `chunking.py`, `embeddings.py`, `store.py`):

```bash
uv run scripts/ingest_docs.py --rebuild                  # PDF → ChromaDB (Gemini embeddings)
uv run scripts/ingest_docs.py --embedder fake --rebuild  # offline smoke test, no API key
uv run scripts/eval_retrieval.py                         # ChromaDB vector search: hit@1 84%, hit@3 96%, hit@5 100%, MRR@5 0.901
```

- Extraction uses PyMuPDF blocks/fonts/coordinates (not plain `pdftotext`) to drop running
  headers/footers and repeated boilerplate sidebars while keeping specific notes, list items and
  page ranges. The PDF is split into 187 sections with heading-slug IDs; metadata keeps `seccion`,
  `titulo`, `capitulo`, pages, `citation` (`guia-escolar/v1.md#<seccion>`) and a content hash.
- Section IDs that differ from the automatic slug are pinned in `SECTION_ID_ALIASES` inside
  `src/bsaa/knowledge/ingest.py`. Chroma is the **only** ingestion output: there is no generated
  Markdown/JSONL corpus.
- `EmbeddingCache` (`.cache/embeddings.sqlite`) avoids paying again for unchanged chunks. Set
  `BSAA_GEMINI_API_KEY` in `.env` for Gemini embeddings; offline tests use `FakeEmbedder`.
- The generated `.chroma/` index is **committed for the MVP** so deployment does not re-ingest the
  PDF. It was built with `gemini-embedding-2`; the deployed service still needs
  `BSAA_GEMINI_API_KEY` to embed each question. Rebuild it only when the corpus changes with
  `uv run scripts/ingest_docs.py --rebuild`.
- `.cache/` is ignored by git; licensing of the source manual is still undecided, so do not publish
  generated text until that is settled.

1. ChromaDB vector baseline on the 25 RAG golden cases: **hit@1 84%, hit@3 96%, hit@5 100%,
   MRR@5 0.901**. Next: compare vector vs hybrid + rerank on the golden.
2. Decide the document versioning strategy (the core unsolved problem) — it gates the corpus shape.
3. Draft the Pydantic tool contracts (including `get_bitacora` over a bitácora store) and the LLM
   client, replacing `MockAgentService` with the LangGraph agent.
4. Deploy the `/health` skeleton early, so account/Docker/platform problems surface while classes are
   still running. It also answers whether the platform gives a persistent disk for the SQLite
   checkpointer and the bitácora store (SDD §4.7).

CLI (`bsaa` / `main.py`): `run`, `resume`, `approve`, `list-pending`, `api`.
API (FastAPI): `GET /health` (público), `POST /turns`, `GET /pending`,
`POST /threads/{id}/resume`, `POST /threads/{id}/approval` (protegidos con Bearer token).
The current `AgentService` implementation is `MockAgentService` (in-memory, no LLM); the real graph
will replace it behind the same interface.

1. Golden v1 is written in `data/golden/` (30 cases). Next: build the eval harness and the offline
   table regeneration.
2. Decide the document versioning strategy (the core unsolved problem) — it gates the corpus shape.
3. Draft the Pydantic tool contracts (including `get_bitacora` over a bitácora store) and the LLM
   client, replacing `MockAgentService` with the LangGraph agent.
4. Deploy the `/health` skeleton early, so account/Docker/platform problems surface while classes are
   still running. It also answers whether the platform gives a persistent disk for the SQLite
   checkpointer and the bitácora store (SDD §4.7).

**Open questions:** versioning strategy, refusal/escalation boundaries, incident severity taxonomy,
handwriting OCR feasibility, how much handwritten history gets digitized (the bitácora fetch only
sees entries registered through the agent), and persistent-disk support in the deploy platform, which
the SQLite checkpointer and the store both need.

**Reviewer note:** the mock skeleton ships with `.env.example` and offline tests (`uv run pytest`).
Setup will stay reproducible as the real agent replaces the mock.

## 8. External review notes (v0)

- **Domain–requirements fit:** real problem (version drift and unhandled situations) with a clear
  user, and a natural justification for an agent over a fixed flow.
- **Alignment:** covers RAG with citations, LangGraph + HITL, idempotent writes, and long-term memory
  as a distinction option.
- **v1 focus:** keep scope bounded (defer attendance/OCR), design explicit versioning
  (`is_active`/effective date), use synthetic/anonymized data for minors/PII in a public repo, and
  pin Python `>=3.12,<3.14`.

## 9. Documentation

- [`docs/SDD.md`](docs/SDD.md) — software design document (agent decision, orchestration, contract).
- [`data/golden/`](data/golden/README.md) — golden set v1 (30 cases), format and rules.
- [`docs/REFERENCES.md`](docs/REFERENCES.md) — local reference implementation and course material.
- [`docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md)
  — text version of the requirements PDF.
- [`status.md`](status.md) — living status.

**Reference implementation rule.** BSAA uses the bootcamp class repository
(`/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen`) as a **hard guide** for project
structure and engineering conventions — module layout, versioned prompts, Pydantic contracts, tool
policy, LangGraph orchestration, evals/scripts, golden format, tests and CI — while keeping its own
domain, corpus, tools, prompts and golden cases. It is a strong default, not a rigid mandate:
deviate when justified and record why. The rule is in
[`docs/SDD.md` §9](docs/SDD.md#9-reference-implementation-rule--use-the-guide-repo-as-a-hard-guide);
the path mapping is in [`docs/REFERENCES.md`](docs/REFERENCES.md). The guide repo is a local
reference, not vendored and never copied domain-wise.
