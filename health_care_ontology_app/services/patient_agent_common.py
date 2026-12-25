"""Shared pieces for the patient agent: the Neo4j read, the concept search, the
read-only check and the default model calls. Used by services/patient_agent_v2.py.
"""

from __future__ import annotations

import json
import re
from typing import Callable

from enterprise.observability import trace_span

CONCEPT_INDEX = "multi_million_ontology_concept_embeddings"
CONCEPT_K = 5
WRITE_WORDS = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|CALL|LOAD|FOREACH)\b", re.I)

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

def _json_call(model: str, prompt: str) -> dict:
    from langchain_ollama import ChatOllama

    from core.metrics_llm import record_usage

    msg = ChatOllama(model=model, temperature=0, format="json").invoke(prompt)
    record_usage(msg)
    return json.loads(msg.content)


def _text_call(model: str, prompt: str) -> str:
    from langchain_ollama import ChatOllama

    from core.metrics_llm import record_usage

    msg = ChatOllama(model=model, temperature=0).invoke(prompt)
    record_usage(msg)
    return str(msg.content)


def default_model() -> str:
    from core.config import get_settings

    return get_settings()["ollama_model"]


def _default_json(prompt: str) -> dict:
    return _json_call(default_model(), prompt)


def _default_text(prompt: str) -> str:
    return _text_call(default_model(), prompt)


def llm_for(model: str | None) -> tuple[Callable[[str], dict], Callable[[str], str]]:
    """JSON and text callables bound to one model. None uses the configured default model."""
    name = model or default_model()
    return (lambda prompt: _json_call(name, prompt)), (lambda prompt: _text_call(name, prompt))


def _default_embed(text: str) -> list[float] | None:
    from services.diagnosis_linker import _ollama_embed

    return _ollama_embed(text)


def _query_label(cypher: str) -> str:
    """First node label in the query, for tracing. Values are never recorded."""
    m = re.search(r"\(\s*\w*\s*:\s*(\w+)", cypher or "")
    return m.group(1) if m else "none"


def _neo4j_runner(cypher: str, params: dict) -> list[dict]:
    from neo4j import GraphDatabase

    from core.config import get_settings

    s = get_settings()
    driver = GraphDatabase.driver(s["neo4j_uri"], auth=(s["neo4j_username"], s["neo4j_password"]))
    try:
        with driver.session(database=s["neo4j_database"]) as session:
            with trace_span("neo4j.query", {"db.system": "neo4j", "db.label": _query_label(cypher)}):
                return [dict(r) for r in session.run(cypher, **params)]
    finally:
        driver.close()


# ------------------------------------------------------------ input check

NOT_A_QUESTION_MESSAGE = (
    "Please ask a question about this patient, for example: "
    "What diagnoses does this patient have? or Which branch is this patient at?"
)
_QUESTION_WORDS = {
    "what", "which", "when", "who", "whom", "whose", "where", "why", "how",
    "does", "do", "did", "is", "are", "was", "were", "has", "have", "can", "could", "will", "would", "should",
}
_REQUEST_WORDS = {"tell", "list", "show", "give", "summarise", "summarize", "describe", "explain", "name", "count", "find"}


def looks_like_question(text: str) -> bool:
    """True for a question or a request about the patient; False for words such as 'Great'."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    if "?" in stripped:
        return True
    words = re.findall(r"[a-z]+", stripped.lower())
    if len(words) < 2:
        return False
    return words[0] in _QUESTION_WORDS or any(w in _REQUEST_WORDS for w in words)
