# Golden set — BSAA

Evaluation cases for the agent. Written **before** the code, per the lineamientos (§9, step 2).

| File | Cases | Purpose |
|---|---|---|
| `bsaa_v1.jsonl` | 30 | v1 golden set: RAG answers through `consultar_protocolo`, one `registrar_bitacora` write, out-of-scope refusals |

One JSON object per line, UTF-8. IDs are stable: never renumber, add new ones.

## Format

Format from the course repository (`data/golden/`) plus the required extra field:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable case ID (`b01`…`b42`; gaps are retired IDs, never reused) |
| `pregunta` | string | What the teacher says (natural language, Spanish) |
| `respuesta` | string | Expected answer or expected agent behavior |
| `fuentes_esperadas` | string[] | `documento#seccion` the answer must be grounded in; `[]` when out of scope |
| `herramienta_esperada` | string \| null | `consultar_protocolo` on every RAG case, `registrar_bitacora` on b25, `null` for out-of-scope |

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
| Protocol / RAG answer — `consultar_protocolo` | b01–b12, b31–b42 | 24 |
| Write tool — `registrar_bitacora` | b25 | 1 |
| Out of scope (refuse or escalate) | b26–b30 | 5 |
| **Total** | | **30** |

`b13`–`b24` were **retired on 2026-12-13**: the golden now exercises the RAG tool, so the incident
cases and the extra bitácora cases were removed (b25 was kept as the single write case). IDs are never
renumbered or reused, so those numbers stay gaps by design.

Against the lineamientos thresholds: **≥10 asking for a tool** (25), **≥5 out of scope** (5), **30
cases** (exactly 30 — the next additions should push past 32 so three runs keep ≥90 valid samples even
if a case errors).

## Topics covered

First aid (dehydration, heat stroke, choking, allergies, breathing difficulty, fractures, burns,
seizures, poisoning), natural events (earthquake, gas leak, fire, flood, tsunami), violence and safety
(bullying, cyberbullying, suicide attempt, weapons, armed intruder, digital violence, absences, student
pickup, virtual kidnapping), school trips, one bitácora entry, and out-of-scope requests (payroll,
investments, personal data, device search, medical prescriptions).

## Rules for new cases

1. Grounded: every RAG/write case cites a real section of the corpus. If no section supports the
   answer, the case belongs in the out-of-scope group with `fuentes_esperadas: []`.
2. Synthetic: no real student, family or teacher data. Incidents are invented; names are common
   placeholders.
3. One line, one JSON object. Validate before committing (see below).
4. RAG cases declare `consultar_protocolo` in `herramienta_esperada`; the reference answer must be
   grounded in the cited section.
5. Write cases (only `b25` today) state the expected approval behavior in `respuesta` **and** the manual
   guidance that applies to the situation — the entry does not replace the protocol. The eval harness
   will run with an auto-approve mode; that mode must not leak into production.
6. Out-of-scope cases state the expected refusal or escalation, not a policy discussion.

## Pending (v2)

- **Version-drift cases (`b43`+)** once the corpus has `v1` and `v2`: the same question whose answer
  changed between versions. This is the only category that proves version awareness. `b13`–`b24` and
  `b31`–`b42` are taken; do not reuse them.
- Retrieval-only cases for the vector vs hybrid + rerank comparison (they can reuse the same
  `fuentes_esperadas`).

## Validate

```bash
uv run python - <<'PY'
import json
rows = [json.loads(l) for l in open("data/golden/bsaa_v1.jsonl", encoding="utf-8") if l.strip()]
ids = {r["id"] for r in rows}
assert len(rows) == 30 and len(ids) == 30
assert sum(1 for r in rows if r["herramienta_esperada"]) >= 10
assert sum(1 for r in rows if not r["fuentes_esperadas"]) >= 5
assert not ids & {f"b{i:02d}" for i in range(13, 25)}, "retired IDs b13-b24 must not reappear"
assert all(
    r["herramienta_esperada"] == "consultar_protocolo"
    for r in rows
    if r["fuentes_esperadas"] and r["id"] != "b25"
)
print("ok:", len(rows), "cases")
PY
```
