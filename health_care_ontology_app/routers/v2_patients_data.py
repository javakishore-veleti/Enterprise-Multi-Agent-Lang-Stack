"""v2 endpoints: Neo4j patient schemas and patient batch staging."""

from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from core.auth import verify_api_key
from services import patient_schema, patients_data

router = APIRouter(prefix="/v2", tags=["v2"], dependencies=[Depends(verify_api_key)])


class SettingsBody(BaseModel):
    location: str


class PopulateBody(BaseModel):
    folders: list[str] = Field(min_length=1)


def _parse_date(value: Optional[str], field: str) -> Optional[date]:
    if value is None or value == "":
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field} must be YYYY-MM-DD")


def _settings_payload(location: str) -> dict:
    return {"location": location, "storage_type": patients_data.storage_type_for(location)}


# ---------------------------------------------------------------------------
# Neo4j schemas
# ---------------------------------------------------------------------------

@router.get("/neo4j/schemas/{schema_key}/status")
def get_schema_status(schema_key: str):
    if not patient_schema.is_known_schema(schema_key):
        raise HTTPException(status_code=404, detail=f"Unknown schema_key: {schema_key}")
    try:
        return patient_schema.get_status(schema_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j unavailable: {type(exc).__name__}")


@router.post("/neo4j/schemas/{schema_key}/upsert")
def upsert_schema(schema_key: str):
    if not patient_schema.is_known_schema(schema_key):
        raise HTTPException(status_code=404, detail=f"Unknown schema_key: {schema_key}")
    try:
        return patient_schema.upsert_schema(schema_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j upsert failed: {type(exc).__name__}")


# ---------------------------------------------------------------------------
# Patients data settings
# ---------------------------------------------------------------------------

@router.get("/patients-data/settings")
def get_patients_settings():
    return _settings_payload(patients_data.load_location())


@router.put("/patients-data/settings")
def put_patients_settings(body: SettingsBody):
    try:
        record = patients_data.save_location(body.location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _settings_payload(record["location"])


# ---------------------------------------------------------------------------
# Batches and populate jobs
# ---------------------------------------------------------------------------

@router.get("/patients-data/batches")
def list_patient_batches(
    status: Literal["pending", "ingested", "all"] = "all",
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
):
    start = _parse_date(date_from, "date_from")
    end = _parse_date(date_to, "date_to")
    if start and end and start > end:
        raise HTTPException(status_code=400, detail="date_from must not be after date_to")
    try:
        return patients_data.list_batches(status=status, date_from=start, date_to=end)
    except patients_data.StorageUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/patients-data/populate", status_code=202)
def start_populate(body: PopulateBody):
    try:
        return patients_data.start_populate_job(body.folders)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except patients_data.StorageUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/patients-data/populate/jobs/{job_id}")
def get_populate_job(job_id: str):
    job = patients_data.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown job_id")
    return job
