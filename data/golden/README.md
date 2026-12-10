# Golden set — BSAA

Evaluation cases for the agent. Written **before** the code, per the lineamientos (§9, step 2).

| File | Cases | Purpose |
|---|---|---|
| `bsaa_v1.jsonl` | 30 | v1 golden set: RAG answers, write-tool requests, out-of-scope refusals |

One JSON object per line, UTF-8. IDs are stable: never renumber, add new ones.

## Format

Format from the course repository (`data/golden/`) plus the required extra field:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable case ID (`b01`…`b30`) |
| `pregunta` | string | What the teacher says (natural language, Spanish) |
| `respuesta` | string | Expected answer or expected agent behavior |
| `fuentes_esperadas` | string[] | `documento#seccion` the answer must be grounded in; `[]` when out of scope |
| `herramienta_esperada` | string \| null | `consultar_protocolo` is implicit in RAG cases; explicit here only for writes (`registrar_incidente`, `registrar_bitacora`), `null` otherwise |

`respuesta` is the **reference** answer, not an exact string match: accuracy is judged with LLM-as-judge,
and citation correctness is checked separately against `fuentes_esperadas`.

## Corpus ID convention

`<documento>/<version>.md#<seccion>`

- `documento`: slug of the manual (`guia-escolar`).
- `version`: `v1`, `v2`, … — the versioning model is still open (SDD §4.1); the path is reserved now
  so citations in the golden, the answers and the logs use one format.
- `seccion`: heading slug — lowercase, accents stripped, spaces to hyphens, punctuation removed
  (`Riñas entre alumnos` → `rinas-entre-alumnos`).

Section IDs must stay stable across versions, otherwise "same section, new version" cannot be tested.

## Distribution

| Category | IDs | Count |
|---|---|---|
| Protocol / RAG answer | b01–b13 | 13 |
| Write tool — `registrar_incidente` | b14–b21 | 8 |
| Write tool — `registrar_bitacora` | b22–b25 | 4 |
| Out of scope (refuse or escalate) | b26–b30 | 5 |
| **Total** | | **30** |

Against the lineamientos thresholds: **≥10 asking for a tool** (12), **≥5 out of scope** (5),
**30 cases** (exactly 30 — the next additions should push past 32 so three runs keep ≥90 valid
samples even if a case errors).

## Topics covered

First aid (dehydration, heat stroke, choking, snake bite), natural events (earthquake, gas leak),
violence and safety (bullying, cyberbullying, suicide attempt, weapons, absences, student pickup,
virtual kidnapping, fights between students/parents, teacher violence), narcotics, bomb threat,
infirmary supplies, and misbehaving requests (payroll, investments, personal data, device search,
medical prescriptions).

## Rules for new cases

1. Grounded: every RAG/write case cites a real section of the corpus. If no section supports the
   answer, the case belongs in the out-of-scope group with `fuentes_esperadas: []`.
2. Synthetic: no real student, family or teacher data. Incidents are invented; names are common
   placeholders.
3. One line, one JSON object. Validate before committing (see below).
4. Tool cases must state the expected approval behavior in `respuesta` — writes are approval-gated.
   The eval harness will run with an auto-approve mode; that mode must not leak into production.
5. Out-of-scope cases state the expected refusal or escalation, not a policy discussion.

## Pending (v2)

- **Version-drift cases (`b31`+)** once the corpus has `v1` and `v2`: the same question whose answer
  changed between versions. This is the only category that proves version awareness.
- Retrieval-only cases for the vector vs hybrid + rerank comparison (they can reuse the same
  `fuentes_esperadas`).

## Validate

```bash
uv run python - <<'PY'
import json
rows = [json.loads(l) for l in open("data/golden/bsaa_v1.jsonl", encoding="utf-8") if l.strip()]
assert len(rows) == 30 and len({r["id"] for r in rows}) == 30
assert sum(1 for r in rows if r["herramienta_esperada"]) >= 10
assert sum(1 for r in rows if not r["fuentes_esperadas"]) >= 5
print("ok:", len(rows), "cases")
PY
```
