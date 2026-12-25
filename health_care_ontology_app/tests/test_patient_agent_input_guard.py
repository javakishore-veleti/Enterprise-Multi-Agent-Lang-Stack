"""Patient agent v2: non-questions run no tools; planner search terms come from the question (offline)."""

import pytest

from services import patient_agent_common as common
from services import patient_agent_v2 as v2

SCHEMA = {"labels": {"Patient": ["patient_id", "treatment"]}, "relationships": ["HAS_DIAGNOSIS"]}


def no_calls(*args, **kwargs):
    raise AssertionError("a tool or model was called for input that is not a question")


@pytest.mark.parametrize("text", ["Great", "ok", "thanks", "", "   "])
def test_non_questions_are_not_questions(text):
    assert common.looks_like_question(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "What diagnoses does this patient have?",
        "Which branch is this patient at?",
        "Summarise this patient in one sentence.",
        "Does this patient have hypertension?",
        "Tell me the treatment",
    ],
)
def test_questions_and_requests_are_accepted(text):
    assert common.looks_like_question(text) is True


def test_great_runs_no_tools_and_no_model():
    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "Great",
        schema=SCHEMA, generate_json=no_calls, answer_text=no_calls, run_query=no_calls, embed=no_calls,
    )
    assert result["input_rejected"] is True
    assert result["steps"] == []
    assert result["supported"] is None
    assert result["answer"] == common.NOT_A_QUESTION_MESSAGE
    assert result["trace"] == ["input:not-a-question"]


def test_normal_question_is_not_input_rejected():
    replies = iter([
        {"tool": "finish", "args": {}},
        {"supported": True, "reason": "ok"},
    ])
    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "What treatment was recorded?",
        schema=SCHEMA,
        generate_json=lambda prompt: next(replies),
        answer_text=lambda prompt: "Chemotherapy was recorded.",
        run_query=lambda cypher, params: [{"treatment": "Chemotherapy"}],
        embed=lambda text: None,
    )
    assert result["input_rejected"] is False


def test_planner_cannot_search_a_term_that_is_not_in_the_question():
    ran = []

    def run_query(cypher, params):
        ran.append(cypher)
        return []

    replies = iter([{"tool": "diagnosis_lookup", "args": {"term": "Type 2 diabetes mellitus"}}])
    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "What treatment was recorded?",
        schema=SCHEMA,
        generate_json=lambda prompt: next(replies),
        answer_text=lambda prompt: "No record.",
        run_query=run_query,
        embed=lambda text: None,
    )
    assert "plan:term-not-in-question" in result["trace"]
    assert not any(v2.DIAGNOSIS_LOOKUP_CYPHER in c for c in ran)


def test_planner_may_search_a_term_from_the_question():
    seen = []

    def run_query(cypher, params):
        seen.append(params)
        return [{"name": "Hypertension"}]

    replies = iter([{"tool": "diagnosis_lookup", "args": {"term": "hypertension"}}, {"tool": "finish", "args": {}}, {"supported": True, "reason": "ok"}])
    v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "Does this patient have hypertension?",
        schema=SCHEMA,
        generate_json=lambda prompt: next(replies),
        answer_text=lambda prompt: "Yes.",
        run_query=run_query,
        embed=lambda text: None,
    )
    assert seen, "the lookup should run when its term is in the question"


def test_route_returns_input_rejected_for_great(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from routers import v2_neo4j_patients_search

    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    monkeypatch.setattr(v2, "ask_patient_agent_v2", lambda pid, q: v2._ask_patient_agent_v2_impl(
        pid, q, schema=SCHEMA, generate_json=no_calls, answer_text=no_calls, run_query=no_calls, embed=no_calls,
    ))
    response = TestClient(app).post("/v2/neo4j/patients/P2026122415591700000001/agent-v2-ask", json={"question": "Great"})
    assert response.status_code == 200
    assert response.json()["input_rejected"] is True
