# 04 Patient question agent

The patient details page (`/patients/multi-million-search/<patient ID>`) has an "Ask about this patient" accordion. It has two kinds of question:

- **Fixed questions** (summary, diagnoses, treatment). Each one runs a fixed read-only Cypher query. No model is used. The answer text is built from the rows.
- **Free-text questions**. A LangGraph agent turns the question into one read-only Cypher query, runs it on Neo4j, and writes a short answer from the rows.

This page describes the free-text agent.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v2/neo4j/patients/{patient_id}` | One patient with stored fields and diagnoses. 404 when unknown. |
| `POST` | `/v2/neo4j/patients/{patient_id}/ask` | Fixed question. Body: `{"question_id": "summary" \| "diagnoses" \| "treatment"}`. |
| `POST` | `/v2/neo4j/patients/{patient_id}/agent-ask` | Free-text question. Body: `{"question": "..."}`, 1 to 500 characters. |

Code: `health_care_ontology_app/services/patient_agent.py` (agent), `services/patient_qa.py` (fixed questions), `routers/v2_neo4j_patients_search.py` (routes), `tests/test_patient_agent.py` (tests).

## The five steps

Each step has an input, what the middleware code does, and an output.

### 1 Ground (embedding model, no chat LLM)

- **Input:** the patient ID from the page and the user's question.
- **What happens:** a fixed read-only query reads the patient's stored values (diagnoses with codes, branch, department, treatment, record type, gender, admission date). The question is embedded with the embedding model. The concept vector index (`multi_million_ontology_concept_embeddings`, 768 dimensions, cosine) is searched for the five closest `MultiMillionOntologyConcept` nodes.
- **Output:** a text block with the patient's values and the five concept names with their scores. Step 2 reads it.
- **Why:** the model can't know this patient's stored names or the ontology names that match a question such as "high blood pressure" (stored as "Hypertension"). Ground supplies them.
- **Where the concepts come from:** the index schema is created on the Data Management > Patient Schemas page. The v2 embedding sync (`POST /v2/embedding/sync`) fills it with the 75 concepts from `healthcare_ontology_multi_million.owl`.
- **Failure:** if the embedding or the concept search fails, the step records it in the trace and the agent continues with the patient values only.

### 2 Generate (LLM)

- **Input:** the user's question (the same one step 1 embedded) and the Ground output. On a retry, also the rule that step 3 rejected the previous query for.
- **What happens:** the prompt combines the schema text, the rules, the Ground output, and the question. The LLM writes one read-only Cypher query that uses the `$patient_id` parameter. The LLM does not write the answer here.
- **Output:** one Cypher query text. It goes to step 3.
- **Model:** `OLLAMA_MODEL` (default `qwen2.5:latest`), called with JSON output and temperature 0.

### 3 Validate (rules, no model)

A query is rejected if it:
- contains a write or procedure keyword (CREATE, MERGE, DELETE, DETACH, SET, REMOVE, DROP, CALL, LOAD, FOREACH);
- does not start with MATCH, OPTIONAL MATCH or WITH;
- does not use `$patient_id`, or does not bind the patient with `patient_id: $patient_id` or `p.patient_id = $patient_id`;
- uses a node label other than Patient, Diagnosis or Branch;
- uses a relationship other than HAS_DIAGNOSIS or AT_BRANCH;
- reads a property that the label does not have.

A rejected query goes back to step 2 with the reason. After three attempts the agent stops and returns a safe failure message. Queries without a LIMIT get `LIMIT 50` added.

### 4 Execute (Neo4j)

Neo4j runs the query with `patient_id` as its only parameter. The result is at most 50 rows.

### 5 Answer (LLM)

- **Input:** the question and up to 20 returned rows.
- **What happens:** the LLM writes a 1 to 3 sentence answer. It must use only the rows and must say when a value is missing or null.
- **Output:** the answer text. The page also shows the rows, the query, and the trace.

## Where the schema comes from

The schema text the model reads is written by hand in `services/patient_agent.py`:

- `SCHEMA`: the text in the prompt.
- `PROPERTIES`: the labels and properties the validator checks.
- `RELATIONSHIPS`: the relationship names the validator accepts.

These match the `MERGE` statements in `services/patient_loader.py`, which loads the batches. They are not read from Neo4j, not from the OWL file, and not from pySHACL. Nothing checks that the three copies still match the loader. If the loader changes and these don't, valid queries are rejected or new fields are missed.

**Planned fix:** ask Neo4j for its labels, properties and relationship types each time the agent runs (for example with `db.labels()`, `db.relationshipTypes()` and `db.schema.nodeTypeProperties()`), instead of keeping the three hand-written copies. Neo4j reports what is stored, so a property that no record has yet will not appear.

## Safety

- The model never chooses the patient. The patient ID is always the `$patient_id` parameter, set from the page URL.
- Only reads are allowed, and validation blocks anything else before Neo4j sees it.
- Validation checks structure and schema names. It does not check meaning, so a valid query can still answer the wrong question.

## Known limits

- The answers depend on the local model. In testing on the loaded data, `llama3.2:latest` and `mistral:latest` both wrote wrong queries for some questions. Validation caught the schema errors, but a wrong answer was still possible. `qwen2.5:latest` is the configured model and needs to be tested the same way.
- Only the free-text path goes through the agent. The fixed questions are plain queries and don't need a model.
- Nothing in this path measures answer quality yet. A test set of questions with expected answers is the next step.

## Checking it

Ask a question through the page, or call the endpoint directly:

```bash
curl -s -X POST "http://127.0.0.1:8000/v2/neo4j/patients/<patient_id>/agent-ask" \
  -H "Content-Type: application/json" -d '{"question": "What diagnoses does this patient have?"}'
```

The response includes `answer`, `cypher`, `rows`, `grounding`, `attempts`, `trace`, and `rejected`.

## v2 (current free-text path)

Endpoint: `POST /v2/neo4j/patients/{patient_id}/agent-v2-ask`. Code: `services/patient_agent_v2.py`. The page uses v2. v1 stays in place.

What changed from v1:

- **Tool choice, one step at a time.** The first step always reads the patient's stored values (`patient_facts`). After that the model picks one tool per step: `diagnosis_lookup` (term), `concept_search`, `run_cypher` (a validated, patient-scoped query, written by the model), or `finish`. A call that repeats an earlier tool and arguments ends the loop. At most four steps.
- **Schema from Neo4j.** Labels, relationship types and properties come from `db.labels()`, `db.relationshipTypes()` and `db.schema.nodeTypeProperties()`, cached for five minutes. The hand-written copy is no longer used by v2. Neo4j reports only what is stored.
- **Answer check.** After the answer is written, a second model call checks it against the observations. An answer the check cannot support is replaced with "I could not confirm this answer from the patient's records", and the draft is kept in the response.
- **Refusals never count as a pass** in the question set.

Question set: `health_care_ontology_app/tests/patient_agent_eval/cases.json`. Run it against the live data with:

```bash
cd health_care_ontology_app
OLLAMA_MODEL=llama3.2:latest ../.venv/bin/python scripts/eval_patient_agent.py --agent v2
```

Result with `llama3.2:latest` on the loaded patient: 6 of 7 cases pass. The one miss is "Does this patient have hypertension?". The check refused the answer because the model could not phrase "no record of hypertension" in a way the check accepted. A stronger model is expected to do better; this has not been tested with `qwen2.5:latest`, which is not installed on the development machine.
