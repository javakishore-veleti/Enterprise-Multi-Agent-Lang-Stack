"""v2 endpoints: criteria options and async patient data generation."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core.auth import verify_api_key
from services import generation_criteria, generation_jobs

router = APIRouter(prefix="/v2", tags=["v2"], dependencies=[Depends(verify_api_key)])


class GenerateBody(BaseModel):
    record_count: int
    departments: list[str] = Field(default_factory=list)
    treatments: list[str] = Field(default_factory=list)
    record_types: list[str] = Field(default_factory=list)
    lab_tests: list[str] = Field(default_factory=list)


@router.get("/generation/criteria-options")
def get_criteria_options():
    try:
        return generation_criteria.criteria_options()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Ontology unavailable: {type(exc).__name__}")


@router.post("/patients-data/generate", status_code=202)
def start_generation(body: GenerateBody):
    try:
        return generation_jobs.start_generation(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/patients-data/generate/jobs/{job_id}")
def get_generation_job(job_id: str):
    job = generation_jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Unknown job_id: {job_id}")
    return job
