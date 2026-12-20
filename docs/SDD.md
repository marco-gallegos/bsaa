# Software Design Document (SDD) — Basic School Assistant AI Agent

- **Project:** BSAA (Basic School Assistant AI)
- **Document type:** Software Design Document (draft)
- **Version:** v0.4
- **Date:** 2026-11-26 · **Last updated:** 2026-12-19
- **Source requirements:** `docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`
- **Status:** Draft — actively being written alongside validation

## 1. Purpose

Define the architecture, scope, and delivery path for the final bootcamp project: an AI agent that
helps basic-school teachers in Mexico work better with internal operational protocols, incidents, and
administrative records.

## 2. Background and problem statement

Teachers in Mexican public schools must follow internal operational manuals ("manuales operativos")
that are extensive and updated randomly several times per year. The latest version is effectively
unknown to most teachers and school directors, leading to unhandled situations.

The primary user is a public-school teacher. She has
many contacts who are also basic-school teachers, useful as pilot users / evaluators. The agent must:

1. Answer protocol questions from a large document set, with citations and version awareness.
2. Record warning incidents (harm to a child, illegal situations, teacher misconduct) via a flow that
   includes human approval and escalation.
3. Maintain a daily/periodic logbook (**bitácora**) for long-term situations and evidence, including
   longitudinal conflict tracking (e.g., two children's evolving conflict).
4. Support repetitive administrative tasks (attendance from handwritten notebooks).

## 3. Goals and non-goals

**Goals**
- End-to-end working agent deployed with `/health`, evaluated with a golden set, meeting all
  *obligatorios* of the bootcamp lineamientos.
- RAG over versioned internal docs with cited answers.
- Write tools gated by human approval; idempotent; max steps + stop reason.
- Long-term memory/consolidation for the bitácora use case (optional feature candidate).

**Non-goals (initial)**
- Full coverage of every possible school situation on day one; bounded domain first.
- Real handwriting OCR (attendance) in MVP — revisit.

## 4. Proposed solution (validated direction, pre-implementation)

### 4.1 Knowledge layer
- Ingest internal docs into versioned corpus (source, section, version/date).
- RAG with citations to source; retrieval strategy (vector vs hybrid + rerank) chosen later via
  golden-backed comparison.

### 4.2 Agent + tools

MVP tool surface: four tools with Pydantic contracts (lineamientos: ≥3 tools, ≥1 idempotent write):
two reads, two writes.

| Tool | Access | Scope | Effect |
|---|---|---|---|
| `consultar_protocolo` | read-only | shared corpus, every teacher | none; returns the answer with source citation and document version |
| `get_bitacora` | read-only | per teacher | none; fetches the entries in a date window (§4.5.1) |
| `registrar_incidente` | write | per teacher | creates an incident record; approval-gated; idempotent |
| `registrar_bitacora` | write | per teacher | appends a logbook entry; approval-gated; idempotent |

- `user_id` comes from the interface, never from LLM arguments: the API maps the token to a teacher;
  the CLI takes it from local config (`BSAA_USER_ID`).
- Idempotency key: `(user_id, idempotency_key)`. It applies to the two writes only.
- Read tools never call `interrupt()`; approval is a write-path rule, not a general one.
- The two writes are independent tools: `registrar_bitacora` does not require an incident, and a case
  may have either, both or neither.
- Both writes persist in the store of §4.7, never only in the checkpointer.
- `registrar_asistencia` (attendance) stays out of the MVP.

### 4.3 Agent design decision — one agent, not a bare tool call, not a team

Two questions had to be answered before choosing a topology: (a) is an agent necessary at all, or is a
single tool call plus an LLM enough; (b) is one agent enough, or is a team required. The lineamientos
make multi-agent optional, and only valid *"si una métrica de tu golden muestra que mejora respecto a un
solo agente"* — quality, not cost (latency and cost explicitly do not count as quality metrics).

#### 4.3.1 Where BSAA sits

| Autonomy level | What it is | BSAA |
|---|---|---|
| 1. Single call | one prompt, one answer | — |
| 2. Fixed pipeline | retrieve → answer, no decisions | covers the protocol-question path alone |
| 3. Router | one classifier pass to pick a source | post-MVP (source router is an optional feature) |
| 4. Bounded tool loop | model chooses a tool and when to stop, under a budget | **MVP** — the loop itself |
| 5. Agent (graph) | level 4 wrapped in durable state, checkpointing and pause/resume | **MVP** — the harness around the loop (the graph is a mandatory requirement) |

A protocol question on a fresh, known corpus is level 2 — that is the part that reads as "solo un RAG",
and if BSAA only answered questions it would be enough. BSAA is not that product: it must record
incidents and bitácora entries under human approval, resume an interrupted run days later, and refuse
or escalate when out of scope. Those are multi-step decisions with irreversible effects → a bounded
tool loop (level 4) inside a durable graph (level 5).

#### 4.3.2 Why not "just a tool call"

- The *Orquestación* requirement is a LangGraph graph with checkpointing, a demonstrable resume, and
  human approval before every write. A bare tool call cannot pause for hours, cannot resume from the
  last completed step, and cannot record who approved what.
- Writes are irreversible and sensitive (incidents involving minors). Approval before the effect is a
  hard rule, not a UX nicety.
- A single conversation mixes two scopes: answer from shared manuals (read) and record a case (write).

The course rule against wrapping a graph around a single LLM call is respected: the graph exists for
the cases that pay for it, a cycle (`decide` ↔ `act`), an expensive non-repeatable retrieval, and
pause/resume.

#### 4.3.3 Why one agent and not a team

- A team buys independent work, least privilege, and a reviewer with clean context. BSAA has one user,
  one task at a time, and a tool layer that already enforces scope; splitting protocols (read) from
  cases (write) changes **data scope**, not **privilege architecture**.
- A supervisor adds roughly one call per turn and ~3× tokens; a two-agent handoff without a supervisor
  is harder to justify than either extreme.
- Therefore the team is a documented upgrade, not the MVP.

#### 4.3.4 Configurations considered

| Config | What it is | Metrics | Status |
|---|---|---|---|
| **0** | RAG only: one-shot retrieve → answer, no graph | exactitud, citation correctness | baseline for the retrieval slice only; rejected as a deliverable (fails *Orquestación*) |
| **A** | Graph, one agent, the four tools in §4.2, CLI + HTTP API | exactitud, citation correctness, tool-hit, p50/p95, USD per conversation | **MVP — this project's scope and the certification deliverable** |
| **A′** | A + a verification step that checks document vigencia and answer grounding | exactitud on the version-drift slice, added cost per answer | post-MVP upgrade (first candidate) |
| **B** | Supervisor + read-only specialist + write specialist | exactitud (quality only; cost reported as data, never as justification) | post-MVP upgrade, documented not built |

Two compared configurations are mandatory for *Evaluación*, and comparing retrieval strategies counts
as one — so **vector vs hybrid + rerank** satisfies that requirement on its own. Cost per conversation
is computed at list price even when using a free tier, as the lineamientos require.

#### 4.3.5 MVP scope and upgrade paths

This is a real-world product delivered in stages. The MVP is **A**: the thinnest architecture that meets
every mandatory requirement end to end. **A′** and **B** are not cuts for later convenience — they are
upgrade paths with explicit adoption criteria:

- **A′ (verifier)** enters when golden exactitud on version-drift cases falls below target. It adds one
  call per protocol answer, is checkpointed **before** the answer or write is produced, and can do
  nothing more than re-retrieve or refuse (no side effects).
- **B (team)** enters only if a golden *quality* metric improves with separated contexts. A cost or
  latency improvement never justifies it under the lineamientos.
- Either may still be pulled into the MVP before 2027-01-29 if the golden says so; otherwise they ship
  as documented upgrades with their adoption criterion, which is the justification the reviewer asked
  for.

### 4.4 Orchestration

- LangGraph graph `start → decide → act → decide → … → end`; `decide` carries the budget, `act`
  validates and runs tools through the tool runner.
- Human approval before each write tool via `interrupt()`; resume with `None` input and the same
  `thread_id`; approval audit log (who, when, status).
- Checkpoint the decision **before** the action, and perform no side effect before `interrupt()`.
- Checkpointer: **SQLite** (`SqliteSaver`), fixed — not an open choice. It lives in its own file,
  separate from the bitácora store (§4.7), so checkpoint cleanup never touches records.
- Max steps, stop reason, and timeouts per run.

#### 4.4.1 Interfaces — CLI first, API last

Two thin adapters over one core; neither holds business logic. The graph, tools, approval gate and
audit log live in an interface-agnostic service layer (`run_turn`, `resume`, `approve`), so both
surfaces behave identically and cannot drift.

- **CLI (`bsaa`)** — the primary interface during development and the review surface:
  `bsaa run "..."`, `bsaa resume <thread>`, `bsaa approve <thread>`, `bsaa list-pending`,
  `bsaa eval`. The two commands the rubric asks to demonstrate (*resume* and *approve*) are CLI
  commands, and a reviewer can exercise them on a clean machine without Docker.
- **HTTP API (FastAPI)** — the production interface: `/health`, one endpoint per turn, approval and
  resume endpoints, protected by a token (mapped server-side to `user_id`) plus a rate limit. It
  ships as the **final slice of A**, since deployment is mandatory for certification.
- Both share the SQLite checkpointer, so a run started in the CLI can be approved from the API and
  vice versa; the approval is recorded against the same `thread_id` and audit log.

### 4.5 Memory

- The bitácora **is** the long-term memory: entries accumulate across the six annual periods of basic
  education and are the evidence base for longitudinal tracking. Consolidation remains the optional
  feature; the MVP exposes one read-only fetch over that memory.

#### 4.5.1 `get_bitacora` — date-window fetch

```text
get_bitacora(desde: date, hasta: date | None = None)
```

- `desde` is required; `hasta=None` means "up to now", exclusive of the future, so a run just after
  midnight still covers the previous day.
- Scope: entries registered by the calling teacher. `user_id` comes from the interface, never from LLM
  arguments — same rule as the write tools.
- The tool **only fetches**: the effective window and the entries ordered by date (date, type, text,
  state, id). No aggregation, no prose, no retrieval, no model call. A summary and a search layer are
  post-MVP and will consume this fetch.
- The agent may present the entries but must not add facts or fabricate a summary. An empty window is
  returned as empty, and the response states the applied window so it is never read as exhaustive.
- Read-only: no `interrupt()`, no idempotency key, no side effects.

#### 4.5.2 What it saves, and what it does not

The time-saving table and its arithmetic live in
[`README.md` §3.1](../README.md#31-why-fetching-the-bitácora-saves-a-teacher-time); this section
records the design reasons. Deterministic fetching keeps the read path testable offline, free of
tokens, free of hallucination and reproducible. A date window is the cheapest filter a teacher can
always state, and raw entries are what a later summary or search consumes; inventing a summary now
would add a model failure mode to a read path.

The fetch does **not** summarize (the entries are raw, interpretation is manual), does **not** solve
keyword search, does not group by student (entries are free text with no structured student or topic
field), and does **not** reduce the ~15 min/day of handwriting: the physical log remains the record, so
the digital entry is an index. Cost is anchored on the user's measured ~2 h per lookup and scaled by
entries read, so proportionality is the only assumption (README §3.1). These are deliberate MVP
boundaries; the post-MVP summary and search build on this fetch without changing its contract.

#### 4.5.3 Record status

The handwritten log remains the record. The digital entry is an index to it; when the two disagree, the
physical log prevails. The corpus and the fetch are retrieval aids, and nothing in this design claims
official standing for a printed summary.

### 4.6 Incident flow
- Severity handling (warning/emergency/crisis); structured incident; approval; escalation routing.

### 4.7 Bitácora store — engine TODO (SQLite expected)

`registrar_bitacora` and `registrar_incidente` write durable records, and that store is **not** the
LangGraph checkpointer. Checkpoints are thread-scoped state the graph replays and cleans up; a record
must never live only there, and the approval audit is append-only.

Requirements any engine must meet:

- durable, and independent of the checkpoint lifecycle;
- a unique constraint on `(user_id, idempotency_key)` — idempotency is enforced by the store, not by
  the tool;
- an append-only approval audit (who, when, status);
- concurrent writes from the CLI and the API;
- backup/export across the six ciclos, with an exit to a printed report;
- at-rest protection, because entries describe minors. This is a documented risk; schema does not fix
  it.

**TODO — blocks the deployment, not the schema:** confirm that the deployment platform provides a
persistent disk. The checkpointer is SQLite and is fixed (§4.4), so a restart must find the checkpoint
file; without a persistent disk, a resumed run loses its state and the resume requirement fails before
the store choice matters. With one, both files share the volume and stay separate
(`*-checkpoints.db`, `*-bitacora.db`). SQLite remains the default for local development and tests: it
matches the checkpointer and keeps the offline suite trivial.

The store is an **index to the physical log, not the record** (see §4.5.3). A missing row means "not
digitized", never "did not happen", and the schema must not imply otherwise.

## 5. Requirements mapping

See the "How this matches the project requirements" section in the [README](../README.md). Mandatory
bootcamp areas not yet started: core LLM client, orchestration, evaluation, reliability, production,
engineering/documentation.

## 6. Architecture (target)

CLI (dev) / FastAPI (prod) → interface-agnostic core → LangGraph graph → RAG (retrieval+answer) +
tools (reads free, writes w/ approval) → SQLite checkpoints, versioned corpus, bitácora store (engine
TODO, §4.7) with its date-window fetch. Deployed via API + Dockerfile + `/health`, protected usage.

## 7. Development path (follow-up plan)

Aligned to bootcamp timeline (last session: 2026-12-18; delivery deadline: 2027-01-29):

1. **Phase 0 — Foundation:** repo setup, docs/ requirements capture, SDD, LLM client skeleton,
   CLI skeleton (`bsaa run|resume|approve`).
2. **Phase 1 — Knowledge:** versioned corpus + RAG + citations.
3. **Phase 2 — Agent:** tools + LangGraph orchestration + approval. `get_bitacora` lands first
   because it needs the bitácora store but not the approval path.
4. **Phase 3 — Evaluation & reliability:** golden cases, tests, metrics, failure analysis.
5. **Phase 4 — Production & docs:** FastAPI wrapper (final slice of A), Docker, `/health`, deploy,
   README, cost/latency.

## 8. Risks and open questions

- Document versioning strategy (core problem).
- Refusal/escalation policy boundaries.
- Incident severity taxonomy.
- Handwriting OCR feasibility for attendance.
- **Digital bitácora coverage.** The fetch only sees entries registered through the agent; a
  paper-only log yields an empty or partial result. Mitigation: the response states the applied window
  and never claims exhaustiveness; bulk digitization of past cycles is out of scope.
- **Free-text entries.** No student or topic field, so no per-child retrieval in the MVP. Mitigation:
  it is a documented post-MVP step (search) built on this fetch, not a silent gap.
- **Index vs record.** A digital entry can drift from the handwritten original. Mitigation: the
  physical log prevails and the fetch is never presented as evidence.
- **Expectation gap on savings.** The MVP does not shorten handwriting or keyword search; only a
  known-window lookup shortens. Mitigation: README §3.1 states both limits up front and treats a
  writing-time saving as a school-level decision, not an agent claim.
- **Persistent disk on the deploy platform.** The SQLite checkpointer and the bitácora store both need
  a file that survives restarts; without it, a resumed run loses state and the deployment slice is
  blocked. Mitigation: §4.7 fixes the store requirements, the `/health` skeleton lands early, and the
  engine question stays open only until the deployment slice is exercised.

## 9. Reference implementation rule — use the guide repo as a hard guide

**Rule.** BSAA uses the bootcamp class repository
`/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen` (the "guide repo") as its **hard
guide** for structure and engineering conventions: directory layout, module boundaries, prompt
packaging and versioning, contracts, tools, evals, scripts, data/golden, tests, configuration,
logging and CI. When starting or adding a component, first locate its equivalent in the guide repo
and follow its organization and interfaces closely. "Hard guide" means it is the strong default,
not a rigid mandate: when a guide pattern does not fit BSAA, or a simpler/cleaner approach is
clearly better, deviate and note the reason briefly in the SDD or change log.

The guide repo is a local developer reference, not a dependency: it is **not vendored** and must
not be required to build, test or run BSAA. See [`REFERENCES.md`](REFERENCES.md) for the path mapping.

| Area | Guide repo reference | How BSAA follows it |
|---|---|---|
| Layout | top-level packages (`core/`, `prompting/`, `context/`, `contracts/`, `tools/`, `agents/`, `knowledge/`, `memory/`, `evals/`, `scripts/`, `tests/`, `data/`, `logs/`, `var/`, `reports/`) | same general module boundaries and naming, adapted where the `bsaa` package requires it; the `bsaa` CLI remains the entry point |
| Core LLM | `core/` (`config`, `errors`, `providers`, `llm_client`, `logger`, `pricing`, `usage`) | retry/fallback provider abstraction, `logs/llm_calls.jsonl` per-call JSONL, tokens/cost/latency |
| Prompts | `prompting/promptkit.py`, `prompts/<task>/v<N>.yaml` | prompts outside code, YAML versioned per task, version recorded in logs |
| Contracts & tools | `contracts/`, `tools/`, `agents/tools.py` | Pydantic argument/output models, tool specs, allowlist/policy validation, idempotent writes |
| Orchestration | `agents/` (`budget`, `trace`, `grafo_react`, `checkpoint`, `equipo`) | LangGraph state, `SqliteSaver`, `thread_id`, budget + stop reason, `interrupt()` approval (config A) |
| Knowledge | `knowledge/` (`ingest`, `chunking`, `embeddings`, `store`, `retrieval`, `rerank`, `rewrite`, `rag`) | versioned corpus ingestion, retrieval comparison, cited answers |
| Memory / store | `memory/`, `var/` | bitácora store separate from checkpoints; local state under `var/` |
| Evaluation | `evals/`, `scripts/eval_*.py`, `scripts/compare_*.py`, `scripts/report.py` | golden loader, LLM-as-judge, trajectory checks, config comparison tables |
| Golden data | `data/golden/*.jsonl` | one JSON object per line, stable IDs, Spanish fields (`id`, `pregunta`, `respuesta`, `fuentes_esperadas` + BSAA's `herramienta_esperada`) |
| Tests & tooling | `tests/`, `.env.example`, `pyproject.toml` ruff/pytest config, `.github/workflows/` | offline fake-provider tests, `uv run pytest`, `uv run ruff check .`, CI quality gate |

**Boundary — borrow structure and conventions, never copy domain.** The guide repo is a ticket-support operator agent.
Per the lineamientos, BSAA must be its own project: do **not** copy its ticket domain, corpus,
tools, golden cases, prompts, sample data or secrets. BSAA supplies its own protocols/corpus,
tools (`consultar_protocolo`, `get_bitacora`, `registrar_incidente`, `registrar_bitacora`), golden
cases and Spanish prompts for basic-school teachers.

**Precedence and deviations.** The lineamientos and this SDD take precedence over the guide repo.
If a guide pattern does not fit BSAA (for example, config B's agent team is not built; BSAA is
config A), use judgment, deviate when justified, and record the reason in this SDD and its change
log rather than silently diverging. The guide is a strong default, not a rigid mandate.

## 10. Change log

- 2026-11-26: SDD draft created from validated idea; requirements text copied into repo.
- 2026-12-09: Added §4.3 (agent design decision: tool call vs single agent vs team, configurations
  A/A′/B), expanded §4.2 tool table and §4.4 orchestration rules; MVP fixed as config A.
- 2026-12-10: v0.2 consistency pass — unified retrieval wording (vector vs hybrid + rerank),
  clarified that level 4 is the loop and level 5 is the harness around it. Added §4.4.1 (CLI first,
  API last); config A now labeled as this project's scope and the certification deliverable.
- 2026-12-12: v0.3 — added `get_bitacora` (read-only date-window fetch; the summary is deferred to
  post-MVP) to the tool surface (§4.2, §4.5.1), documented its limits and the index-vs-record rule
  (§4.5.2–§4.5.3); the time-saving justification lives in README §3.1 and is anchored on the measured
  ~2 h lookup and ~15 min/day writing, scaled by entries read; new risks in §8.
- 2026-12-13: fixed the architecture tree — `registrar_bitacora` is an independent tool, not a child
  of `registrar_incidente`, and approval applies to both writes; noted the independence in §4.2. Added
  §4.7: store requirements for the writes and the engine TODO pending the deployment platform's
  persistent disk; both writes are explicitly excluded from the checkpointer. Checkpointer fixed as
  SQLite in §4.4, one file separate from the store.
- 2026-12-19: v0.4 — added §9, reference implementation rule: use the guide repo
  (`/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen`) as a hard guide (strong default,
  not rigid) for structure, conventions and tooling while keeping BSAA's own domain, corpus, tools,
  prompts and golden cases; cross-linked from README, REFERENCES.md and status.md.
