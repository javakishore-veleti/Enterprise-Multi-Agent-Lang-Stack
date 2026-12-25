"""v2: search multi-million Patient nodes in Neo4j. At most 1000 rows per call."""

from fastapi import APIRouter, Depends, HTTPException, Query

from core.auth import verify_api_key
from services import chat_history_store, patient_search

router = APIRouter(prefix="/v2", tags=["v2 patients"], dependencies=[Depends(verify_api_key)])


@router.get("/neo4j/patients/search")
def search(
    patient_id: str = Query("", max_length=100),
    name: str = Query("", max_length=100),
    branch_code: str = Query("", max_length=20),
    gender: str = Query("", max_length=20),
    department: str = Query("", max_length=100),
    treatment: str = Query("", max_length=100),
    diagnosis: str = Query("", max_length=100),
):
    criteria = {
        "patient_id": patient_id, "name": name, "branch_code": branch_code, "gender": gender,
        "department": department, "treatment": treatment, "diagnosis": diagnosis,
    }
    if not any(str(v).strip() for v in criteria.values()):
        raise HTTPException(status_code=400, detail="Add at least one search criterion.")
    try:
        return patient_search.search_patients(criteria)
    except Exception as exc:  # Neo4j unreachable or query failed
        raise HTTPException(status_code=503, detail=f"Neo4j search failed: {exc}") from exc


@router.get("/neo4j/patients/{patient_id}")
def patient_detail(patient_id: str):
    """One patient with all stored fields and their diagnoses."""
    try:
        patient = patient_search.get_patient(patient_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j lookup failed: {exc}") from exc
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.post("/neo4j/patients/{patient_id}/ask")
def ask_patient(patient_id: str, body: dict):
    """Answer one fixed question about this patient. Only the patient's own records are read."""
    from services import patient_qa

    question_id = str(body.get("question_id", ""))
    if question_id not in patient_qa.QUESTIONS:
        raise HTTPException(status_code=422, detail="question_id must be one of: " + ", ".join(patient_qa.QUESTIONS))
    try:
        return patient_qa.answer_question(patient_id, question_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j lookup failed: {exc}") from exc


@router.post("/neo4j/patients/{patient_id}/agent-ask")
def agent_ask(patient_id: str, body: dict):
    """Free-text question about one patient, answered by the patient agent (LLM + Neo4j)."""
    from services import patient_agent

    question = str(body.get("question", "")).strip()
    if not question or len(question) > 500:
        raise HTTPException(status_code=422, detail="question must be 1 to 500 characters")
    try:
        return patient_agent.ask_patient_agent(patient_id, question)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Patient agent failed: {exc}") from exc


@router.post("/neo4j/patients/{patient_id}/agent-v2-ask")
def agent_v2_ask(patient_id: str, body: dict):
    """Free-text question answered by the v2 agent: tool choice, Neo4j schema, answer check."""
    from core.metrics_llm import record_guardrail
    from services import patient_agent_v2

    question = str(body.get("question", "")).strip()
    if not question or len(question) > 500:
        record_guardrail("input", "block")
        raise HTTPException(status_code=422, detail="question must be 1 to 500 characters")
    record_guardrail("input", "pass")
    llm_gate = bool(body.get("llm_gate", False))
    model = body.get("model") or None
    if model is not None:
        from services import ollama_models
        from core.config import get_settings

        if model not in ollama_models.chat_models(get_settings()["ollama_local_url"]):
            raise HTTPException(status_code=422, detail="model is not an installed chat model")
    try:
        options = {}
        if llm_gate:
            options["llm_gate"] = True
        if model is not None:
            options["model"] = model
        reply = patient_agent_v2.ask_patient_agent_v2(patient_id, question, **options)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Patient agent v2 failed: {exc}") from exc
    try:
        reply["turn_id"] = chat_history_store.append_turn(patient_id, question, reply)
    except (OSError, ValueError) as exc:
        reply["turn_id"] = None
        reply["history_error"] = str(exc)
    return reply


@router.get("/neo4j/patients/{patient_id}/chats")
def patient_chats(patient_id: str, limit: int = Query(10, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Saved questions and replies for one patient, newest first, paged."""
    try:
        return chat_history_store.list_turns(patient_id, limit=limit, offset=offset)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
