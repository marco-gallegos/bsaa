# BSAA — Project Status

> Living status doc for follow-up. Last updated: **2026-12-10**.

## Current phase

**Design review (SDD v0.2) → Phase 0 implementation.** No product code yet (uv scaffold only).

Interfaces: the `bsaa` CLI is the development and review surface; FastAPI + `/health` + protected
public URL is the final slice of **A** (this project's scope and the certification deliverable).

Agent design settled: **config A** (one LangGraph agent, 3 tools, approval-gated writes) is the MVP;
version verifier (A′) and supervisor team (B) are documented upgrades with golden-gated adoption
criteria. See `docs/SDD.md` §4.3 and `README.md` §2/§4.

## What we are solving

Basic-school teachers in Mexico's public education system must apply protocols from extensive internal
operational manuals ("manuales operativos") that update randomly n times per year — nobody knows the
latest version, causing unhandled situations.

Agent mission:
1. Answer protocol questions from internal docs, with citations, version-aware (RAG).
2. Record warning incidents (harm to child, illegal situations, teacher misconduct) w/ approval + escalation.
3. Maintain bitácora / long-term memory (longitudinal tracking of evolving conflicts).
4. Support repetitive attendance handling.

## Docs in repo

- `docs/Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md` — text version of requirements PDF.
- `docs/SDD.md` — Software Design Document v0.2 (draft).
- `README.md` — what we solve + requirements alignment.
- `data/golden/` — golden set v1 (30 cases) and its format.
- `docs/REFERENCES.md` — local class repo and course library (not vendored).
- `Guia-de-Intervencion-para-Situaciones-de-Emergencia-Crisis.pdf` — candidate corpus document (276 pp.;
  source/licensing to be decided before it is used for RAG).

## Requirements alignment (bootcamp mandatory)

| Area | Status |
|---|---|
| Problem & design | ✅ Strong; agent design documented (SDD §4.3) |
| Agent & tools | 🟡 Designed (3 tools), not implemented |
| Orchestration | 🟡 Designed (`decide ⇄ act`, `interrupt`, resume), not implemented |
| Knowledge (RAG + citations) | ✅ Aligned; versioning gap |
| Evaluation | 🟡 Golden v1 (30 cases); harness pending |
| Core LLM / Reliability / Production / Engineering | ❌ Not started |

Optional fits: long-term memory w/ consolidation, CI.

## Candidate tool plan (MVP)

1. `consultar_protocolo` — read-only RAG tool (citations + version).
2. `registrar_incidente` — write, idempotent, approval-gated.
3. `registrar_bitacora` — write, idempotent, approval-gated.
4. Later: `registrar_asistencia`.

## Stakeholder

- **Primary:** the project owner's wife — a public-school teacher (the main user).
- She has **many contacts who are also basic-school teachers** — potential pilot users, feedback
  source, and golden-case testers.

## Next steps

1. Build the eval harness for the 30 golden cases (`data/golden/bsaa_v1.jsonl`).
2. Define the corpus and its versioning model (the core unsolved problem).
3. Draft Pydantic tool contracts, the LLM client skeleton, and the CLI skeleton
   (`bsaa run|resume|approve`).
4. Deploy the `/health` skeleton early, so account/Docker/platform issues surface while classes are
   still running.

## Open questions

- Doc versioning strategy (core problem).
- Refusal / escalation policy.
- Incident severity taxonomy.
- Handwriting OCR for attendance.
