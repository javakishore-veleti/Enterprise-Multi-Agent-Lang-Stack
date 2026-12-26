from services import patient_agent_v2 as v2
from services import patient_quality as pq

FULL = {
    "treatment": "Chemotherapy", "department": "Oncology", "record_type": "Inpatient",
    "gender": "F", "admitted_on": "2026-01-10", "branch_code": "BR-SOUTH",
    "diagnoses": [{"code": "E11", "name": "Type 2 diabetes mellitus"}],
}


def test_full_record_meets_every_criterion():
    result = pq.evaluate(FULL)
    assert result["met_count"] == result["total"] == 7
    assert result["missing"] == []
    assert result["version"]


def test_missing_values_are_listed_by_label():
    row = {**FULL, "treatment": None, "branch_code": "  ", "diagnoses": [{"code": None, "name": None}]}
    result = pq.evaluate(row)
    assert "has a treatment plan" in result["missing"]
    assert "has a branch code" in result["missing"]
    assert "has at least one diagnosis" in result["missing"]
    assert result["met_count"] == 4


def test_empty_optional_match_counts_as_no_diagnosis():
    assert "has at least one diagnosis" in pq.evaluate({**FULL, "diagnoses": []})["missing"]


def test_answer_prompt_receives_the_quality_result():
    prompts = []
    v2.ask_patient_agent_v2(
        "P1", "How good is this patient?", schema={"classes": [], "properties": []},
        generate_json=lambda prompt: {"supported": True},
        answer_text=lambda p: prompts.append(p) or "Seven of seven criteria are met.",
        run_query=lambda c, p: [FULL],
        embed=lambda t: None,
    )
    answer_prompt = prompts[0]
    assert '"met_count": 7' in answer_prompt
    assert '"total": 7' in answer_prompt
