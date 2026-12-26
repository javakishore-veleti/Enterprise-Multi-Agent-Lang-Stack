"""Patient agent v2: schema from Neo4j, validation, tool loop, answer check, eval scoring (offline)."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import v2_neo4j_patients_search
from services import patient_agent_common as common
from services import patient_agent_v2 as v2
from services import patient_eval

SCHEMA = {
    "labels": {
        "Patient": ["patient_id", "first_name", "last_name", "treatment", "department", "admitted_on"],
        "Diagnosis": ["code", "name"],
        "Branch": ["branch_code"],
    },
    "relationships": ["HAS_DIAGNOSIS", "AT_BRANCH"],
}

def bare(trace):
    """Trace entries without their timing, for comparing step names."""
    return [t.split(" (")[0] for t in trace]



def scripted(items):
    it = iter(items)
    return lambda prompt: next(it)


# ---- schema

def test_load_schema_reads_labels_relationships_and_properties():
    def runner(cypher, params):
        if "db.labels" in cypher:
            return [{"label": "Patient"}, {"label": "Diagnosis"}]
        if "relationshipTypes" in cypher:
            return [{"relationshipType": "HAS_DIAGNOSIS"}]
        return [
            {"nodeType": ":`Patient`", "propertyName": "treatment"},
            {"nodeType": ":`Patient`", "propertyName": "patient_id"},
            {"nodeType": ":`Diagnosis`", "propertyName": "code"},
        ]

    schema = v2.load_schema(runner, now=lambda: 1000.0)
    assert schema["labels"] == {"Patient": ["patient_id", "treatment"], "Diagnosis": ["code"]}
    assert schema["relationships"] == ["HAS_DIAGNOSIS"]


def test_schema_text_lists_labels_and_relationships():
    text = v2.schema_text(SCHEMA)
    assert "- Patient: patient_id, first_name" in text
    assert "Relationship types: HAS_DIAGNOSIS, AT_BRANCH" in text


# ---- validation against the schema

def test_validation_uses_schema_from_database():
    ok = "MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis) RETURN d.name LIMIT 5"
    assert v2.validate_cypher_v2(ok, SCHEMA) is None


def test_validation_rejects_label_relationship_and_property_missing_from_schema():
    base = "MATCH (p:Patient {patient_id: $patient_id})"
    assert "no node label 'Department'" in v2.validate_cypher_v2(base + ", (x:Department) RETURN x LIMIT 5", SCHEMA)
    assert "no relationship 'TREATMENT'" in v2.validate_cypher_v2(base + "-[:TREATMENT]->(t) RETURN t LIMIT 5", SCHEMA)
    assert "Diagnosis has no property 'treatment'" in v2.validate_cypher_v2(
        base + "-[:HAS_DIAGNOSIS]->(d:Diagnosis) RETURN d.treatment LIMIT 5", SCHEMA)


def test_validation_blocks_writes_and_unscoped_queries():
    assert "write" in v2.validate_cypher_v2("MATCH (p:Patient {patient_id: $patient_id}) DETACH DELETE p", SCHEMA)
    assert "$patient_id" in v2.validate_cypher_v2("MATCH (p:Patient) RETURN p LIMIT 5", SCHEMA)


# ---- the loop

def test_loop_runs_a_tool_then_answers_and_checks(monkeypatch):
    rows = [{"name": "Type 2 diabetes mellitus", "code": "E11"}]
    # The stored record comes back empty, so the planner still runs and picks the lookup.
    run_query = lambda cypher, params: [] if cypher == common.PATIENT_CONTEXT_CYPHER else rows
    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes?", schema=SCHEMA,
        generate_json=scripted([
            {"tool": "diagnosis_lookup", "args": {"term": "diab"}},
            {"tool": "finish", "args": {}},
            {"supported": True, "reason": "matches the row"},
        ]),
        answer_text=lambda prompt: "The patient has Type 2 diabetes mellitus (E11).",
        run_query=run_query,
        embed=lambda t: None,
    )
    assert out["answer"] == "The patient has Type 2 diabetes mellitus (E11)."
    assert out["supported"] is True
    assert out["attempts"] == 2
    assert [s["tool"] for s in out["steps"]] == ["patient_facts", "diagnosis_lookup"]
    assert out["rows"] == rows
    assert "plan:finish" in bare(out["trace"])


def test_invalid_tool_name_finishes_safely():
    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes?", schema=SCHEMA,
        generate_json=scripted([{"tool": "delete_everything", "args": {}}, {"supported": True}]),
        answer_text=lambda p: "No data was gathered.",
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert [s["tool"] for s in out["steps"]] == ["patient_facts"]
    assert any(t.startswith("plan:invalid-tool") for t in out["trace"])


def test_step_limit_stops_the_loop():
    calls = []

    def planner(prompt):
        calls.append(prompt)
        terms = ["diab", "asth", "anem", "feve", "zzzz"]
        return {"tool": "diagnosis_lookup", "args": {"term": terms[len(calls) - 1]}}

    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes, asthma, anemia or fever?", schema=SCHEMA,
        generate_json=lambda p: planner(p) if "Available tools" in p else {"supported": True},
        answer_text=lambda p: "Nothing found.",
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert out["attempts"] == v2.MAX_STEPS
    assert "plan:step-limit" in bare(out["trace"])


def test_planner_is_skipped_when_the_stored_record_already_answers():
    def no_planner(prompt):
        if "You answer one question" in prompt:
            raise AssertionError("planner model must not run when the record has rows")
        return {"supported": True}

    out = v2.ask_patient_agent_v2(
        "P1", "How good is this patient?", schema=SCHEMA,
        generate_json=no_planner,
        answer_text=lambda p: "The record has a treatment.",
        run_query=lambda c, p: [{"treatment": "Chemotherapy"}],
        embed=lambda t: None,
    )
    assert [s["tool"] for s in out["steps"]] == ["patient_facts"]
    assert "plan:finish-record-read" in bare(out["trace"])


def test_run_cypher_retries_after_rejection_then_runs_the_safe_query():
    ran = []
    out = v2.ask_patient_agent_v2(
        "P1", "What is the branch?", schema=SCHEMA,
        generate_json=scripted([
            {"tool": "run_cypher", "args": {}},
            {"cypher": "MATCH (p:Patient) RETURN p"},                        # no patient filter: rejected
            {"cypher": "MATCH (p:Patient {patient_id: $patient_id})-[:AT_BRANCH]->(b:Branch) RETURN b.branch_code AS branch"},
            {"tool": "finish", "args": {}},
            {"supported": True},
        ]),
        answer_text=lambda p: "The branch is BR-SOUTH.",
        run_query=lambda c, p: [] if c == common.PATIENT_CONTEXT_CYPHER else (ran.append((c, p)) or [{"branch": "BR-SOUTH"}]),
        embed=lambda t: None,
    )
    cypher_runs = [r for r in ran if r[0] != common.PATIENT_CONTEXT_CYPHER]
    assert len(cypher_runs) == 1 and cypher_runs[0][1] == {"patient_id": "P1"}
    assert "LIMIT" in out["cypher"]
    assert out["rows"] == [{"branch": "BR-SOUTH"}]
    assert out["rejected"] is False


def test_concept_search_failure_is_an_observation_not_a_crash():
    def boom(text):
        raise RuntimeError("model down")

    out = v2.ask_patient_agent_v2(
        "P1", "high blood pressure?", schema=SCHEMA,
        generate_json=scripted([{"tool": "concept_search", "args": {}}, {"tool": "finish"}, {"supported": True}]),
        answer_text=lambda p: "Not found.",
        run_query=lambda c, p: [],
        embed=boom,
    )
    assert out["steps"][1]["tool"] == "concept_search"
    assert out["steps"][1]["summary"].startswith("error")
    assert out["answer"] == "Not found."


def test_unsupported_answer_is_replaced_and_draft_kept():
    out = v2.ask_patient_agent_v2(
        "P1", "What is the age?", schema=SCHEMA,
        generate_json=scripted([{"tool": "finish"}, {"supported": False, "reason": "age is not in the rows"}]),
        answer_text=lambda p: "The patient is 53 years old.",
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert out["supported"] is False
    assert out["draft_answer"] == "The patient is 53 years old."
    assert out["answer"].startswith("I could not confirm")


def test_check_error_leaves_support_unknown():
    def check_boom(prompt):
        if "Check the answer" in prompt:
            raise RuntimeError("no model")
        return {"tool": "finish"}

    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes?", schema=SCHEMA, generate_json=check_boom,
        answer_text=lambda p: "ok", run_query=lambda c, p: [], embed=lambda t: None,
    )
    assert out["supported"] is None
    assert out["answer"] == "ok"


# ---- route

def test_v2_route_validates_question_and_returns_result(monkeypatch):
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    client = TestClient(app)
    assert client.post("/v2/neo4j/patients/P1/agent-v2-ask", json={"question": " "}).status_code == 422
    monkeypatch.setattr(v2, "ask_patient_agent_v2", lambda pid, q: {"answer": "ok", "question": q})
    assert client.post("/v2/neo4j/patients/P1/agent-v2-ask", json={"question": "What diagnoses does this patient have?"}).json()["answer"] == "ok"


# ---- question set and scoring

CASES = Path(__file__).parent / "patient_agent_eval" / "cases.json"


def test_question_set_is_well_formed():
    cases = patient_eval.load_cases(CASES)
    assert len(cases) >= 5
    assert all(c["contains_any"] for c in cases)


def test_scoring_rules():
    case = {"patient_id": "P", "question": "q", "contains_any": ["diabetes"], "absent_any": ["hypertension"]}
    assert patient_eval.score(case, "Type 2 DIABETES mellitus.") is True
    assert patient_eval.score(case, "Diabetes and hypertension.") is False
    assert patient_eval.score(case, "Nothing recorded.") is False


def test_run_cases_reports_pass_rate():
    cases = [
        {"patient_id": "P", "question": "a", "contains_any": ["yes"]},
        {"patient_id": "P", "question": "b", "contains_any": ["yes"]},
    ]
    report = patient_eval.run_cases(cases, lambda pid, q: {"answer": "yes" if q == "a" else "no", "attempts": 1})
    assert report["total"] == 2 and report["passed"] == 1


def test_load_cases_rejects_missing_fields(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('[{"question": "q"}]', encoding="utf-8")
    with pytest.raises(ValueError):
        patient_eval.load_cases(bad)


def test_first_step_is_always_patient_facts():
    seen = []
    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes?", schema=SCHEMA,
        generate_json=lambda p: ({"tool": "finish"} if "Available tools" in p else {"supported": True}),
        answer_text=lambda p: "ok",
        run_query=lambda c, p: seen.append(c) or [{"treatment": "X"}],
        embed=lambda t: None,
    )
    assert out["steps"][0]["tool"] == "patient_facts"
    assert seen and seen[0] == common.PATIENT_CONTEXT_CYPHER


def test_repeated_call_ends_the_loop():
    out = v2.ask_patient_agent_v2(
        "P1", "Does this patient have diabetes?", schema=SCHEMA,
        generate_json=scripted([
            {"tool": "diagnosis_lookup", "args": {"term": "patient"}},
            {"tool": "diagnosis_lookup", "args": {"term": "patient"}},   # repeat: finish
            {"supported": True},
        ]),
        answer_text=lambda p: "ok",
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert [s["tool"] for s in out["steps"]] == ["patient_facts", "diagnosis_lookup"]
    assert any(t.startswith("plan:repeat") for t in out["trace"])


def test_refusal_is_never_a_pass_even_with_a_matching_word():
    case = {"patient_id": "P", "question": "q", "contains_any": ["no", "not"]}
    assert patient_eval.score(case, "I could not confirm this answer from the patient's records.") is False
