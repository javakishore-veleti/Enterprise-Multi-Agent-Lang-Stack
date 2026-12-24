"""v2: search multi-million Patient nodes in Neo4j. At most 1000 rows per call."""

from fastapi import APIRouter, Depends, HTTPException, Query

from core.auth import verify_api_key
from services import patient_search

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
