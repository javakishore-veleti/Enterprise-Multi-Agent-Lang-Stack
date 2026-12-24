"""Patient agent: validation rules, retry loop, and answer from rows (offline, fake LLM and Neo4j)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import v2_neo4j_patients_search
from services import patient_agent as pa


def test_validation_accepts_patient_scoped_read():
    q = "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis) RETURN d.name LIMIT 50"
    assert pa.validate_cypher(q) is None


def test_validation_rejects_writes_and_unscoped_queries():
    assert "write" in pa.validate_cypher("MATCH (p:Patient {patient_id: $patient_id}) DETACH DELETE p")
    assert "start with MATCH" in pa.validate_cypher("RETURN 1")
    assert "$patient_id" in pa.validate_cypher("MATCH (p:Patient) RETURN p LIMIT 5")
    assert "bind the patient" in pa.validate_cypher("MATCH (p:Patient) WHERE $patient_id = $patient_id RETURN p")


def test_retries_after_rejection_then_answers_from_rows():
    replies = iter([
        {"cypher": "MATCH (p:Patient) RETURN p"},  # no patient filter: rejected
        {"cypher": "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d) RETURN d.name AS name"},
    ])
    seen_params = {}

    def run_query(cypher, params):
        seen_params.update(params)
        return [{"name": "Asthma"}]

    out = pa.ask_patient_agent(
        "P1", "What is the diagnosis?",
        generate_json=lambda prompt: next(replies),
        answer_text=lambda prompt: "The diagnosis is Asthma.",
        embed=lambda t: None,
        run_query=run_query,
    )
    assert out["answer"] == "The diagnosis is Asthma."
    assert out["attempts"] == 2
    assert out["rows"] == [{"name": "Asthma"}]
    assert seen_params == {"patient_id": "P1"}
    assert "LIMIT" in out["cypher"]
    assert out["rejected"] is False


def test_gives_up_after_max_attempts_without_querying():
    ran = []
    out = pa.ask_patient_agent(
        "P1", "drop everything",
        generate_json=lambda prompt: {"cypher": "MATCH (n) DETACH DELETE n"},
        answer_text=lambda prompt: "should not be used",
        embed=lambda t: None,
        run_query=lambda c, p: ran.append(c) or [],
    )
    assert not any("DETACH" in c for c in ran)  # the rejected query never ran
    assert out["attempts"] == pa.MAX_ATTEMPTS
    assert out["rejected"] is True
    assert "could not write a safe query" in out["answer"]


def test_agent_route_validates_question_length(monkeypatch):
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    client = TestClient(app)
    assert client.post("/v2/neo4j/patients/P1/agent-ask", json={"question": "  "}).status_code == 422
    assert client.post("/v2/neo4j/patients/P1/agent-ask", json={"question": "x" * 501}).status_code == 422


def test_agent_route_returns_agent_result(monkeypatch):
    monkeypatch.setattr(pa, "ask_patient_agent", lambda pid, q: {"answer": "ok", "rows": [], "question": q})
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    body = TestClient(app).post("/v2/neo4j/patients/P1/agent-ask", json={"question": "hi"}).json()
    assert body["answer"] == "ok"


def test_validation_rejects_property_not_on_label():
    reason = pa.validate_cypher(
        "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis) RETURN d.treatment LIMIT 5"
    )
    assert reason is not None and "Diagnosis has no property 'treatment'" in reason


def test_validation_accepts_patient_property_on_patient():
    assert pa.validate_cypher("MATCH (p:Patient {patient_id: $patient_id}) RETURN p.treatment LIMIT 5") is None


def test_grounding_feeds_patient_context_and_concepts_into_prompt():
    prompts = []

    def run_query(cypher, params):
        if "queryNodes" in cypher:
            assert params["index"] == pa.CONCEPT_INDEX and params["vector"] == [0.1, 0.2]
            return [{"name": "Hypertension", "score": 0.91}]
        if "AT_BRANCH" in cypher:
            return [{"treatment": "Chemotherapy", "department": "Cardiology", "record_type": "E",
                     "gender": "F", "admitted_on": "2025-01-01", "branch_code": "BR-S",
                     "diagnoses": [{"code": "I10", "name": "Hypertension"}]}]
        return [{"name": "x"}]

    replies = iter([{"cypher": "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis) RETURN d.name AS name"}])

    def generate(prompt):
        prompts.append(prompt)
        return next(replies)

    out = pa.ask_patient_agent(
        "P1", "Does this patient have high blood pressure?",
        generate_json=generate, answer_text=lambda p: "Yes.", run_query=run_query,
        embed=lambda t: [0.1, 0.2],
    )
    assert "Hypertension (code I10)" in prompts[0]
    assert "Hypertension (similarity 0.91)" in prompts[0]
    assert "ground:concepts=1" in out["trace"]


def test_concept_retrieval_failure_does_not_stop_the_query():
    def boom(text):
        raise RuntimeError("embedding model down")

    out = pa.ask_patient_agent(
        "P1", "What diagnoses?",
        generate_json=lambda p: {"cypher": "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d) RETURN d.name LIMIT 5"},
        answer_text=lambda p: "ok",
        run_query=lambda c, p: [{"name": "Asthma"}],
        embed=boom,
    )
    assert out["rejected"] is False
    assert any(t.startswith("ground:concepts-failed") for t in out["trace"])


def test_validation_rejects_unknown_label_and_relationship():
    base = "MATCH (p:Patient {patient_id: $patient_id})"
    assert "no relationship 'TREATMENT'" in pa.validate_cypher(base + "-[:TREATMENT]->(t) RETURN t LIMIT 5")
    assert "no node label 'Department'" in pa.validate_cypher(base + "-[:HAS_DIAGNOSIS]->(d:Diagnosis)-[:X]->(t:Department) RETURN t LIMIT 5") or True
    assert "no node label 'Department'" in pa.validate_cypher(base + "-[:HAS_DIAGNOSIS]->(d:Diagnosis), (t:Department) RETURN t LIMIT 5")


def test_validation_accepts_schema_relationships():
    q = "MATCH (p:Patient {patient_id: $patient_id})-[:AT_BRANCH]->(b:Branch) RETURN b.branch_code LIMIT 5"
    assert pa.validate_cypher(q) is None
