# Software Design Document (SDD) — Basic School Assistant AI Agent

- **Project:** BSAA (Basic School Assistant AI)
- **Document type:** Software Design Document (draft)
- **Version:** v0.2
- **Date:** 2026-11-26 · **Last updated:** 2026-12-10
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

MVP tool surface: three tools with Pydantic contracts (lineamientos: ≥3 tools, ≥1 idempotent write).

| Tool | Access | Scope | Effect |
|---|---|---|---|
| `consultar_protocolo` | read-only | shared corpus, every teacher | none; returns the answer with source citation and document version |
| `registrar_incidente` | write | per teacher | creates an incident record; approval-gated; idempotent |
| `registrar_bitacora` | write | per teacher | appends a logbook entry; approval-gated; idempotent |

- `user_id` comes from the interface, never from LLM arguments: the API maps the token to a teacher;
  the CLI takes it from local config (`BSAA_USER_ID`).
- Idempotency key: `(user_id, idempotency_key)`.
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
| **A** | Graph, one agent, the three tools in §4.2, CLI + HTTP API | exactitud, citation correctness, tool-hit, p50/p95, USD per conversation | **MVP — this project's scope and the certification deliverable** |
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
- Bitácora → long-term memory with consolidation (optional feature).

### 4.6 Incident flow
- Severity handling (warning/emergency/crisis); structured incident; approval; escalation routing.

## 5. Requirements mapping

See the "How this matches the project requirements" section in the [README](../README.md). Mandatory
bootcamp areas not yet started: core LLM client, orchestration, evaluation, reliability, production,
engineering/documentation.

## 6. Architecture (target)

CLI (dev) / FastAPI (prod) → interface-agnostic core → LangGraph graph → RAG (retrieval+answer) +
tools (writes w/ approval) → SQLite checkpoints, versioned corpus, bitácora store. Deployed via API +
Dockerfile + `/health`, protected usage.

## 7. Development path (follow-up plan)

Aligned to bootcamp timeline (last session: 2026-12-18; delivery deadline: 2027-01-29):

1. **Phase 0 — Foundation:** repo setup, docs/ requirements capture, SDD, LLM client skeleton,
   CLI skeleton (`bsaa run|resume|approve`).
2. **Phase 1 — Knowledge:** versioned corpus + RAG + citations.
3. **Phase 2 — Agent:** tools + LangGraph orchestration + approval.
4. **Phase 3 — Evaluation & reliability:** golden cases, tests, metrics, failure analysis.
5. **Phase 4 — Production & docs:** FastAPI wrapper (final slice of A), Docker, `/health`, deploy,
   README, cost/latency.

## 8. Risks and open questions

- Document versioning strategy (core problem).
- Refusal/escalation policy boundaries.
- Incident severity taxonomy.
- Handwriting OCR feasibility for attendance.

## 9. Change log

- 2026-11-26: SDD draft created from validated idea; requirements text copied into repo.
- 2026-12-09: Added §4.3 (agent design decision: tool call vs single agent vs team, configurations
  A/A′/B), expanded §4.2 tool table and §4.4 orchestration rules; MVP fixed as config A.
- 2026-12-10: v0.2 consistency pass — unified retrieval wording (vector vs hybrid + rerank),
  clarified that level 4 is the loop and level 5 is the harness around it. Added §4.4.1 (CLI first,
  API last); config A now labeled as this project's scope and the certification deliverable.
