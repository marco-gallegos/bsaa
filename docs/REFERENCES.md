# Reference material (local, outside this repo)

BSAA is a project of the bootcamp, so there is a **reference implementation** and a **course library**
on the development machine. Neither is vendored here: this repo must contain its own domain, corpus,
tools, golden and evaluations (lineamientos §1). These paths are for the developer, not for a reviewer
cloning the project.

| Path | What it is | Use it for |
|---|---|---|
| `/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen` | Class repository (ticket-support domain) | Reference implementation |
| `/mnt/hdd/curso_ai_engineer` | Course library: transcripts, summaries, glossary | Class material and teacher feedback |

## Rule — use the guide repo as a hard guide

Per [`SDD.md` §9](SDD.md#9-reference-implementation-rule--use-the-guide-repo-as-a-hard-guide),
when implementing any BSAA component, first find its equivalent in
`/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen` and follow its directory layout,
module boundaries, naming, and tooling conventions (prompts as versioned YAML outside code,
Pydantic contracts, tool policy runner, LangGraph checkpointing, golden JSONL format, compare/eval
scripts, offline tests, CI). This is a strong default, not a rigid mandate: if a guide pattern does
not fit BSAA or a clearly better approach exists, deviate and record the reason in the SDD.

**Rule boundary:** borrow structure and conventions only. Never copy the guide repo's ticket
domain, corpus, tools, golden cases, prompts, sample data or secrets into BSAA. The lineamientos
and SDD take precedence; documented deviations belong in the SDD change log.

## Reference implementation — `/home/gallem/cf/Bootcamp_AI_Engineer_Codigofacilito_2nd_Gen`

| Area | Path | What to take |
|---|---|---|
| Golden format | `data/golden/*.jsonl` | JSONL conventions (one case per line, `id`, `pregunta`, `fuentes_esperadas`, `respuesta`) — BSAA adds `herramienta_esperada` |
| Evaluation | `scripts/eval_retrieval.py`, `scripts/compare_*.py`, `scripts/report.py` | Harness structure: load golden, run configs, aggregate metrics, render a results table |
| LLM client | `core/` | Retry/fallback pattern, per-call JSONL logs (tokens, cost, latency), provider abstraction |
| Prompts | `prompts/<task>/` | Prompt layout and versioning **outside** the code |
| Contracts | `contracts/` | Pydantic models for tool args and structured outputs |
| Tools | `tools/` | Tool registration, allowlist and validation pattern |
| Orchestration | `agents/`, `react_agents/` | LangGraph state/reducers, `SqliteSaver`, `thread_id`, resume; `agents/equipo` for `interrupt()` approval (reference only — BSAA is config A) |
| Tests | `tests/` | Fake provider, offline test patterns |
| Evaluation data | `data/golden/rag_v*.jsonl`, `router_v*.jsonl` | Retrieval metrics and config-comparison examples |

**Do not copy from it:** the ticket domain, its corpus, its tools, its golden cases or its prompts.
The lineamientos are explicit — an operator-agent with other tickets does not count as your own
project.

## Course library — `/mnt/hdd/curso_ai_engineer`

- `resources/courses/ai-engineer-2ed/lessons/*/summary.md` — class summaries (agent vs tool call,
  LangGraph durability, multi-agent, HITL).
- Class 12 (`12-multiagent-hitl`) — the teacher's review of the proposal and the rubric guidance for
  the cost/latency/precision table.
- `resources/glossary.yaml` — ASR corrections (useful when reading transcripts).

## Official requirements

In-repo, so a reviewer has it without the local paths:

- [`Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md`](Lineamientos_Proyecto_Final_AI_Engineer_2aEd.md)
  — the mandatory components, optional features and grading.
