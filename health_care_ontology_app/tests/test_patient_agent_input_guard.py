"""Patient agent v2: non-questions run no tools; planner search terms come from the question (offline)."""

import pytest

from services import patient_agent_common as common
from services import patient_agent_v2 as v2

SCHEMA = {"labels": {"Patient": ["patient_id", "treatment"]}, "relationships": ["HAS_DIAGNOSIS"]}

def bare(trace):
    """Trace entries without their timing, for comparing step names."""
    return [t.split(" (")[0] for t in trace]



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


def test_great_runs_no_tools_and_gets_record_based_suggestions():
    seen = []

    def model(prompt):
        seen.append(prompt)
        return {"questions": [f"Question {i} about the record?" for i in range(10)]}

    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "Great",
        schema=SCHEMA, generate_json=model, answer_text=no_calls, embed=no_calls,
        run_query=lambda cypher, params: [{"treatment": "Chemotherapy", "diagnoses": [{"code": "E11", "name": "Type 2 diabetes"}]}],
    )
    assert result["input_rejected"] is True
    assert result["steps"] == []
    assert result["supported"] is None
    assert result["answer"] == v2.REJECT_INTRO
    assert result["trace"] == ["input:not-a-question"]
    assert len(result["suggestions"]) == 10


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
    assert "plan:term-not-in-question" in bare(result["trace"])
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


# ---- LLM gate (optional first node of the same graph)

def gate_says(is_question, reason="model"):
    return lambda prompt: {"is_question": is_question, "reason": reason}


def test_llm_gate_rejects_non_question_before_any_tool():
    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "Great",
        schema=SCHEMA, llm_gate=True,
        generate_json=lambda prompt: {"is_question": False, "reason": "a remark"} if "Decide whether" in prompt else no_calls(),
        answer_text=no_calls, run_query=no_calls, embed=no_calls,
    )
    assert result["input_rejected"] is True
    assert result["gate"] == {"mode": "llm", "is_question": False, "reason": "a remark", "fallback": False}
    assert [t.split(" (")[0] for t in result["trace"]] == ["gate:not-a-question", "reject:not-a-question"]
    assert result["trace"][0].startswith("gate:not-a-question (")
    assert result["steps"] == []


def test_llm_gate_accepts_phrasing_the_keyword_rule_would_reject():
    replies = iter([
        {"is_question": True, "reason": "asks about diagnoses"},
        {"tool": "finish", "args": {}},
        {"supported": True, "reason": "ok"},
    ])
    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "Diagnoses please",
        schema=SCHEMA, llm_gate=True,
        generate_json=lambda prompt: next(replies),
        answer_text=lambda prompt: "No diagnoses were looked up.",
        run_query=lambda cypher, params: [{"treatment": "x"}],
        embed=lambda text: None,
    )
    assert result["input_rejected"] is False
    assert result["gate"]["is_question"] is True
    assert bare(result["trace"])[0] == "gate:question"


def test_llm_gate_failure_fails_open_and_keeps_the_agent_running():
    def broken(prompt):
        if "Decide whether" in prompt:
            raise TimeoutError("model down")
        return {"tool": "finish", "args": {}} if "Available tools" in prompt else {"supported": True, "reason": "ok"}

    result = v2._ask_patient_agent_v2_impl(
        "P2026122415591700000001", "What diagnoses does this patient have?",
        schema=SCHEMA, llm_gate=True,
        generate_json=broken,
        answer_text=lambda prompt: "Nothing recorded.",
        run_query=lambda cypher, params: [],
        embed=lambda text: None,
    )
    assert result["gate"]["fallback"] is True
    assert result["gate"]["is_question"] is None
    assert result["input_rejected"] is False
    assert "gate:fallback:TimeoutError" in bare(result["trace"])


def test_gate_prompt_is_part_of_prompt_versions():
    assert "gate" in v2.prompt_versions()


def test_route_passes_llm_gate_flag(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from routers import v2_neo4j_patients_search

    seen = {}

    def fake(pid, q, **kwargs):
        seen.update(kwargs)
        return {"answer": "ok", "question": q, "input_rejected": False}

    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    monkeypatch.setattr(v2, "ask_patient_agent_v2", fake)
    client = TestClient(app)
    client.post("/v2/neo4j/patients/P1/agent-v2-ask", json={"question": "Diagnoses please", "llm_gate": True})
    assert seen == {"llm_gate": True}


# ---- contextual suggestions for input that is not a question

def test_suggestions_come_from_the_model_when_usable():
    facts = {"treatment": "Chemotherapy"}
    qs = v2.suggest_questions(facts, lambda p: {"questions": ["What was given?", "Was chemotherapy recorded?", "Which branch?"]})
    assert qs == ["What was given?", "Was chemotherapy recorded?", "Which branch?"]


def test_suggestions_fall_back_to_record_values_when_model_fails():
    def broken(prompt):
        raise TimeoutError("model down")

    qs = v2.suggest_questions({"treatment": "Chemotherapy", "diagnoses": ["Type 2 diabetes mellitus"]}, broken)
    assert "Chemotherapy" in " ".join(qs)
    assert "Type 2 diabetes mellitus" in " ".join(qs)
    assert len(qs) <= 10


def test_suggestions_drop_empty_and_duplicate_items():
    out = v2.suggest_questions({}, lambda p: {"questions": ["", "Who is it?", "Who is it?", "What is recorded here?", "  ", "Which branch?"]})
    assert out == ["Who is it?", "What is recorded here?", "Which branch?"]


def test_suggestions_are_capped_at_ten():
    out = v2.suggest_questions({}, lambda p: {"questions": [f"Question number {i}?" for i in range(15)]})
    assert len(out) == 10
