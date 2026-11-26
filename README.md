# BSAA — Basic School Assistant AI

Final project of the **Bootcamp AI Engineer con Python — 2ª Edición** (lineamientos: Agentes de IA en Producción).

> **Fun fact:** "BSAA" echoes the **BSAA** (Bioscience Research and Development Agency) from the *Resident Evil* games — a nod to the survival/assistant theme. Here it stands for **Basic School Assistant AI**.

## What we are solving

Basic-school teachers working in Mexico's public education system must apply protocols from
extensive internal operational manuals ("manuales operativos") that are updated randomly several
times per year. No teacher or school director knows the exact latest version, which produces many
unhandled situations in the classroom.

**Agent mission:** an AI agent that helps a basic-school teacher:
1. Respond correctly from internal operational protocols/documents, with citations, handling
   version drift (the manual changes n times per year).
2. Record warning incidents (harm to a child, illegal situations, teacher misconduct) through a
   structured flow with human approval and escalation.
3. Keep a daily/periodic logbook (**bitácora**) for long-term situations and evidence, including
   longitudinal tracking of evolving situations (e.g., a conflict between two children that grows
   over the school year).
4. Reduce repetitive administrative work such as handwritten-notebook attendance handling.

The primary stakeholder/user is the project owner's wife — the teacher (primary stakeholder/user). She has **many contacts who are also basic-school teachers**, which can serve as pilot users, feedback sources, and golden-case contributors.

## The impact — how protocol updates propagate today

The current flow of a new protocol version is highly bureaucratic and effectively a **1-to-1 notice**:

1. **SEP** (Secretaría de Educación Pública) emits a new version.
2. The **Secretario de Educación** informs mid-level management.
3. Management informs **school directors**.
4. Directors inform **every teacher** at the school.

An update can take ~**3 weeks** just to make schools aware. Teachers then have to read it — and **no one
ensures they actually absorbed the change**. In general, **no one knows if a teacher is aware of all
their protocols**.

This is exactly why the agent matters: teachers answer from an outdated mental model of the manual, and
unhandled situations pile up.

## How this matches the project requirements

Source of truth: [`docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md)

| Bootcamp requirement | Alignment with this idea | Current status |
|---|---|---|
| Problem & design (10 pts) | Clear user (teacher) + problem (outdated manuals → unhandled situations); why agent vs fixed flow (dynamic docs) is the core justification | ✅ Strong |
| Core LLM (retries/backup, versioning, Pydantic, cost/token/latency logs) | Required building block | ❌ Not started |
| Agent & tools (≥3 tools, ≥1 idempotent write, max steps/stop reason) | RAG consult, incident write, bitácora write, attendance tool candidates | ❌ Design pending |
| Knowledge (RAG + citations; strategy chosen with golden number) | Core of the idea; citation + version-aware retrieval needed | ⚠️ Aligned, versioning gap |
| Orchestration (LangGraph + checkpointing; human approval before write) | Incident/bitácora writes need approval | ❌ Not started |
| Evaluation (golden 30+, metrics, configs, failure analysis) | Not yet planned | ❌ Not started |
| Reliability (≥20 tests offline, fake provider, injection tests, cost/latency) | Not yet planned | ❌ Not started |
| Production (/health, deploy, approval, guardrails, cost/latency) | Not yet planned | ❌ Not started |
| Engineering & documentation (modular, README reproducible) | Not yet started | ❌ Not started |

Optional features identified as strong fits: long-term memory with consolidation (bitácora),
CI on GitHub Actions.

## Gemini Review

- **Strong domain–requirements fit:** Solves a real problem (SEP protocol version drift and unhandled classroom situations) for a well-defined user (basic-school teachers), with a natural justification for an agent over a fixed flow (dynamic retrieval across versioned manuals, longitudinal *bitácora* lookup, and approval-gated incident/logbook writes).
- **Bootcamp alignment:** Maps cleanly to RAG with citations, LangGraph + HITL checkpointing, idempotent write tools, and the optional **long-term memory with consolidation** distinction feature via the *bitácora*.
- **Key focus areas for v1:** Keep scope bounded (defer attendance/OCR), design explicit document versioning (`is_active` / effective date metadata), enforce synthetic/anonymized data for minor/PII safety in a public repo, and pin Python `>=3.12,<3.14` for smooth dependency and Docker builds.

## Documentation

- [`docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md) — text version of the requirements PDF.
- [`docs/SDD.md`](docs/SDD.md) — Software Design Document (in progress).

## Current status

**Phase: idea validation → SDD writing.**

No implementation yet. Next steps: finalize SDD, write initial golden cases, start MVP skeleton.
