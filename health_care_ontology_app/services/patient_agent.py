"""Patient-scoped agent (LangGraph): free-text question -> grounding -> Cypher -> Neo4j -> answer.

Steps
- ground: read this patient's own context (diagnoses, branch, department,
  treatment) and find the ontology concepts closest to the question, using the
  concept vector index. Both feed the query prompt, so the model sees the real
  stored values instead of guessing them.
- generate: the LLM writes one read-only Cypher query.
- validate: rules check the query. Failures go back to generate with the reason,
  at most MAX_ATTEMPTS times.
- execute: Neo4j runs the query with the patient ID as a parameter.
- answer: the LLM writes the answer from the returned rows only.

The model never chooses which patient is read.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

MAX_ATTEMPTS = 3
MAX_ROWS = 50
CONCEPT_INDEX = "multi_million_ontology_concept_embeddings"
CONCEPT_K = 5
WRITE_WORDS = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|CALL|LOAD|FOREACH)\b", re.I)

SCHEMA = """
Nodes and properties:
- (:Patient {patient_id, first_name, last_name, date_of_birth, gender, branch_code, admitted_on, department, treatment, record_type})
- (:Diagnosis {code, name})
- (:Branch {branch_code})
Note: treatment, department and record_type are properties of Patient, not of Diagnosis.
Relationships:
- (:Patient)-[:HAS_DIAGNOSIS]->(:Diagnosis)
- (:Patient)-[:AT_BRANCH]->(:Branch)
"""

PROPERTIES = {
    "Patient": {"patient_id", "first_name", "last_name", "date_of_birth", "gender", "branch_code",
                "admitted_on", "department", "treatment", "record_type"},
    "Diagnosis": {"code", "name"},
    "Branch": {"branch_code"},
}

RELATIONSHIPS = {"HAS_DIAGNOSIS", "AT_BRANCH"}

# Fixed, internal grounding queries. The model never writes these.
PATIENT_CONTEXT_CYPHER = """
MATCH (p:Patient {patient_id: $patient_id})
OPTIONAL MATCH (p)-[:AT_BRANCH]->(b:Branch)
OPTIONAL MATCH (p)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
RETURN p.treatment AS treatment, p.department AS department, p.record_type AS record_type,
       p.gender AS gender, p.admitted_on AS admitted_on, b.branch_code AS branch_code,
       collect(DISTINCT {code: d.code, name: d.name}) AS diagnoses
"""

CONCEPT_CYPHER = """
CALL db.index.vector.queryNodes($index, $k, $vector) YIELD node, score
RETURN node.name AS name, score
ORDER BY score DESC
"""

Json = Callable[[str], dict]
Text = Callable[[str], str]
Embed = Callable[[str], list[float] | None]


class AgentState(TypedDict, total=False):
    question: str
    patient_id: str
    grounding: str
    cypher: str
    attempts: int
    error: str | None
    rows: list[dict]
    answer: str
    trace: list[str]


def _patient_context_text(rows: list[dict]) -> str:
    if not rows:
        return "Patient context: no record found."
    r = rows[0]
    diagnoses = [d for d in (r.get("diagnoses") or []) if d and (d.get("code") or d.get("name"))]
    dx = "; ".join(f"{d.get('name') or '?'} (code {d.get('code') or '?'})" for d in diagnoses) or "none"
    return (
        "Patient context (this patient's stored values):\n"
        f"- diagnoses: {dx}\n"
        f"- branch_code: {r.get('branch_code') or 'none'}\n"
        f"- department: {r.get('department') or 'none'}\n"
        f"- treatment: {r.get('treatment') or 'none'}\n"
        f"- record_type: {r.get('record_type') or 'none'}\n"
        f"- gender: {r.get('gender') or 'none'}\n"
        f"- admitted_on: {r.get('admitted_on') or 'none'}"
    )


def _concept_text(rows: list[dict]) -> str:
    names = [f"{r['name']} (similarity {float(r.get('score') or 0):.2f})" for r in rows if r.get("name")]
    if not names:
        return "Ontology concepts closest to the question: none found."
    return "Ontology concepts closest to the question:\n- " + "\n- ".join(names)


def _generate_prompt(state: AgentState) -> str:
    feedback = ""
    if state.get("error"):
        feedback = f"\nYour previous query was rejected: {state['error']}\nWrite a corrected query."
    return f"""You write one read-only Cypher query for a Neo4j graph.
{SCHEMA}
{state.get('grounding', '')}

Rules:
- Start from (p:Patient {{patient_id: $patient_id}}). Use the parameter $patient_id exactly; never a literal ID.
- Read only: MATCH / OPTIONAL MATCH / WITH / RETURN. No CREATE, MERGE, DELETE, SET, REMOVE, CALL.
- Use only the properties listed in the schema.
- When the question names a condition, match the stored diagnosis name or code exactly as it appears in the
  patient context or the concept list above. Do not invent values.
- Return at most {MAX_ROWS} rows (LIMIT {MAX_ROWS}).
{feedback}
Question: {state['question']}
Reply with JSON only: {{"cypher": "..."}}"""


def _answer_prompt(state: AgentState) -> str:
    rows = json.dumps(state.get("rows", [])[:20], default=str)
    return f"""Answer the question using only the rows below. If the rows do not contain the answer, say so.
Do not add facts that are not in the rows. A null value means the value is not recorded: say so.
Keep it to 1-3 sentences.

Question: {state['question']}
Rows: {rows}
Answer:"""


def validate_cypher(cypher: str) -> str | None:
    """Return None if the query is acceptable, otherwise the reason it was rejected."""
    text = " ".join((cypher or "").split())
    if not text:
        return "The query is empty."
    if WRITE_WORDS.search(text):
        return "The query uses a write or procedure keyword. Only reads are allowed."
    if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH)\b", text, re.I):
        return "The query must start with MATCH."
    if "$patient_id" not in text:
        return "The query must filter on the parameter $patient_id."
    if not re.search(r"patient_id\s*:\s*\$patient_id|p\.patient_id\s*=\s*\$patient_id", text):
        return "The query must bind the patient with patient_id = $patient_id."
    for label in re.findall(r"\(\s*\w*\s*:\s*(\w+)", text):
        if label not in PROPERTIES:
            return f"There is no node label '{label}'. Use only Patient, Diagnosis and Branch."
    for rel in re.findall(r"\[\s*\w*\s*:\s*(\w+)", text):
        if rel not in RELATIONSHIPS:
            return f"There is no relationship '{rel}'. Use only HAS_DIAGNOSIS and AT_BRANCH."
    labels = dict(re.findall(r"\((\w+)\s*:\s*(Patient|Diagnosis|Branch)\b", text))
    for var, prop in re.findall(r"\b(\w+)\.(\w+)\b", text):
        if var in labels and prop not in PROPERTIES[labels[var]]:
            return f"{labels[var]} has no property '{prop}'. Use only the listed properties."
    return None


def build_patient_agent(
    *,
    generate_json: Json,
    answer_text: Text,
    run_query: Callable[[str, dict], list[dict]],
    embed: Embed,
):
    """Compile the graph. Callables are injected so tests run without a model or Neo4j."""

    def ground(state: AgentState) -> dict:
        trace = [*state.get("trace", []), "ground"]
        patient_rows = run_query(PATIENT_CONTEXT_CYPHER, {"patient_id": state["patient_id"]})
        parts = [_patient_context_text(patient_rows)]
        try:
            vector = embed(state["question"])
            if vector:
                concepts = run_query(CONCEPT_CYPHER, {"index": CONCEPT_INDEX, "k": CONCEPT_K, "vector": vector})
                parts.append(_concept_text(concepts))
                trace.append(f"ground:concepts={len(concepts)}")
            else:
                parts.append("Ontology concepts closest to the question: unavailable (no embedding).")
                trace.append("ground:no-embedding")
        except Exception as exc:  # retrieval is optional; the query can still run on patient context
            parts.append("Ontology concepts closest to the question: unavailable.")
            trace.append(f"ground:concepts-failed:{type(exc).__name__}")
        return {"grounding": "\n\n".join(parts), "trace": trace}

    def generate(state: AgentState) -> dict:
        out = generate_json(_generate_prompt(state))
        cypher = str(out.get("cypher", "")).strip()
        if "LIMIT" not in cypher.upper():
            cypher = f"{cypher} LIMIT {MAX_ROWS}"
        attempt = int(state.get("attempts") or 0) + 1
        return {
            "cypher": cypher,
            "attempts": attempt,
            "trace": [*state.get("trace", []), f"generate:attempt={attempt}"],
        }

    def validate(state: AgentState) -> dict:
        reason = validate_cypher(state.get("cypher", ""))
        return {"error": reason, "trace": [*state.get("trace", []), f"validate:{'ok' if reason is None else 'rejected'}"]}

    def execute(state: AgentState) -> dict:
        rows = run_query(state["cypher"], {"patient_id": state["patient_id"]})
        return {"rows": rows, "trace": [*state.get("trace", []), f"execute:rows={len(rows)}"]}

    def answer(state: AgentState) -> dict:
        text = answer_text(_answer_prompt(state)).strip()
        return {"answer": text, "trace": [*state.get("trace", []), "answer"]}

    def after_validate(state: AgentState) -> str:
        if state.get("error") is None:
            return "execute"
        if int(state.get("attempts") or 0) < MAX_ATTEMPTS:
            return "generate"
        return "fail"

    def fail(state: AgentState) -> dict:
        return {"answer": f"I could not write a safe query for this question. Last reason: {state.get('error')}"}

    graph = StateGraph(AgentState)
    graph.add_node("ground", ground)
    graph.add_node("generate", generate)
    graph.add_node("validate", validate)
    graph.add_node("execute", execute)
    graph.add_node("answer", answer)
    graph.add_node("fail", fail)
    graph.add_edge(START, "ground")
    graph.add_edge("ground", "generate")
    graph.add_edge("generate", "validate")
    graph.add_conditional_edges("validate", after_validate, {"execute": "execute", "generate": "generate", "fail": "fail"})
    graph.add_edge("execute", "answer")
    graph.add_edge("answer", END)
    graph.add_edge("fail", END)
    return graph.compile()


def _default_json(prompt: str) -> dict:
    from langchain_ollama import ChatOllama

    from core.config import get_settings

    raw = ChatOllama(model=get_settings()["ollama_model"], temperature=0, format="json").invoke(prompt).content
    return json.loads(raw)


def _default_text(prompt: str) -> str:
    from langchain_ollama import ChatOllama

    from core.config import get_settings

    return str(ChatOllama(model=get_settings()["ollama_model"], temperature=0).invoke(prompt).content)


def _default_embed(text: str) -> list[float] | None:
    from services.diagnosis_linker import _ollama_embed

    return _ollama_embed(text)


def _neo4j_runner(cypher: str, params: dict) -> list[dict]:
    from neo4j import GraphDatabase

    from core.config import get_settings

    s = get_settings()
    driver = GraphDatabase.driver(s["neo4j_uri"], auth=(s["neo4j_username"], s["neo4j_password"]))
    try:
        with driver.session(database=s["neo4j_database"]) as session:
            return [dict(r) for r in session.run(cypher, **params)]
    finally:
        driver.close()


def ask_patient_agent(
    patient_id: str,
    question: str,
    *,
    generate_json: Json | None = None,
    answer_text: Text | None = None,
    run_query: Callable[[str, dict], list[dict]] | None = None,
    embed: Embed | None = None,
) -> dict:
    """Run the agent for one patient and return the answer, query, rows, grounding and trace."""
    graph = build_patient_agent(
        generate_json=generate_json or _default_json,
        answer_text=answer_text or _default_text,
        run_query=run_query or _neo4j_runner,
        embed=embed or _default_embed,
    )
    final = graph.invoke({"question": question.strip(), "patient_id": patient_id.strip(), "attempts": 0, "trace": []})
    return {
        "question": question.strip(),
        "answer": final.get("answer", ""),
        "cypher": final.get("cypher"),
        "rows": final.get("rows") or [],
        "grounding": final.get("grounding", ""),
        "attempts": final.get("attempts", 0),
        "trace": final.get("trace", []),
        "rejected": final.get("error") is not None,
    }
