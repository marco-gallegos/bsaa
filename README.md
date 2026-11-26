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

The primary stakeholder/user is a public-school teacher. She has **many contacts who are also basic-school teachers**, which can serve as pilot users,
feedback sources, and golden-case contributors.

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

## Documentation

- [`docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md) — text version of the requirements PDF.
- [`docs/SDD.md`](docs/SDD.md) — Software Design Document (in progress).

## Current status

**Phase: idea validation → SDD writing.**

No implementation yet. Next steps: finalize SDD, write initial golden cases, start MVP skeleton.
