# Software Design Document (SDD) — Basic School Assistant AI Agent

- **Project:** BSAA (Basic School Assistant AI)
- **Document type:** Software Design Document (initial draft)
- **Date:** 2026-11-26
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
- RAG with citations to source; retrieval strategy (vector vs hybrid) chosen later via golden-backed
  comparison.

### 4.2 Agent + tools
- ≥3 tools with Pydantic contracts: protocol consultation, incident registration (write), bitácora
  registration (write), attendance support (candidate).

### 4.3 Orchestration
- LangGraph graph with checkpointing; human approval before each write tool; max steps/stop reason.

### 4.4 Memory
- Bitácora → long-term memory with consolidation (optional feature).

### 4.5 Incident flow
- Severity handling (warning/emergency/crisis); structured incident; approval; escalation routing.

## 5. Requirements mapping

See the "How this matches the project requirements" section in the [README](../README.md). Mandatory
bootcamp areas not yet started: core LLM client, orchestration, evaluation, reliability, production,
engineering/documentation.

## 6. Architecture (target)

Teacher/API client → LangGraph agent → RAG (retrieval+answer) + tools (writes w/ approval) →
long-term memory/bitácora. Deployed via API + Dockerfile + `/health`, protected usage.

## 7. Development path (follow-up plan)

Aligned to bootcamp timeline (last session: 2026-12-18; delivery deadline: 2027-01-29):

1. **Phase 0 — Foundation:** repo setup, docs/ requirements capture, SDD, LLM client skeleton.
2. **Phase 1 — Knowledge:** versioned corpus + RAG + citations.
3. **Phase 2 — Agent:** tools + LangGraph orchestration + approval.
4. **Phase 3 — Evaluation & reliability:** golden cases, tests, metrics, failure analysis.
5. **Phase 4 — Production & docs:** deploy, README, cost/latency.

## 8. Risks and open questions

- Document versioning strategy (core problem).
- Refusal/escalation policy boundaries.
- Incident severity taxonomy.
- Handwriting OCR feasibility for attendance.

## 9. Change log

- 2026-11-26: SDD draft created from validated idea; requirements text copied into repo.
