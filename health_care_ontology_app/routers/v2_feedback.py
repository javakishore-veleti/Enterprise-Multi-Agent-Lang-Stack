"""v2: feedback on agent answers, dataset export, and eval results.

Feedback is stored in feedback.jsonl; eval results in eval_results.json (both under the
system runtime dir). Comments are stored but never logged or put on spans or metrics.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from core.auth import verify_api_key
from services import eval_store, feedback_store

router = APIRouter(prefix="/v2", tags=["v2 feedback and eval"], dependencies=[Depends(verify_api_key)])

RATINGS = ("up", "down")
MAX_COMMENT = 1000


def _text(body: dict, key: str, limit: int) -> str:
    value = str(body.get(key, "") or "").strip()
    if len(value) > limit:
        raise HTTPException(status_code=422, detail=f"{key} must be at most {limit} characters")
    return value


@router.post("/feedback", status_code=201)
def post_feedback(body: dict):
    rating = str(body.get("rating", "")).strip()
    if rating not in RATINGS:
        raise HTTPException(status_code=422, detail="rating must be up or down")
    patient_id = _text(body, "patient_id", 100)
    question = _text(body, "question", 500)
    answer_id = _text(body, "answer_id", 64)
    comment = _text(body, "comment", MAX_COMMENT)
    prompt_versions = body.get("prompt_versions") or {}
    if not isinstance(prompt_versions, dict):
        raise HTTPException(status_code=422, detail="prompt_versions must be an object")
    record = {
        "answer_id": answer_id,
        "patient_id": patient_id,
        "question": question,
        "answer": _text(body, "answer", 4000),
        "rating": rating,
        "comment": comment,
        "prompt_versions": {str(k): str(v)[:32] for k, v in prompt_versions.items()},
        "model": _text(body, "model", 100) or None,
    }
    return {"id": feedback_store.add_feedback(record)}


@router.get("/feedback/summary")
def feedback_summary():
    return feedback_store.summary()


@router.get("/feedback/export")
def feedback_export(rating: str | None = Query(None, max_length=10)):
    if rating is not None and rating not in RATINGS:
        raise HTTPException(status_code=422, detail="rating must be up or down")
    return {"cases": feedback_store.export_cases(rating)}


@router.post("/eval/results", status_code=201)
def post_eval_result(body: dict):
    try:
        result = eval_store.save_result(
            agent=str(body.get("agent", "")),
            total=int(body.get("total", -1)),
            passed=int(body.get("passed", -1)),
            prompt_versions=body.get("prompt_versions") if isinstance(body.get("prompt_versions"), dict) else None,
            ran_at=body.get("ran_at") if isinstance(body.get("ran_at"), str) else None,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result


@router.get("/eval/results")
def get_eval_results():
    return eval_store.latest()
