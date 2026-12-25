"""v2: the Neo4j schema as stored (labels, properties, relationships) and node counts. Read-only."""

from fastapi import APIRouter, Depends, HTTPException

from core.auth import verify_api_key
from services import patient_agent_common
from services.patient_agent_v2 import load_schema

router = APIRouter(prefix="/v2", tags=["v2 patients"], dependencies=[Depends(verify_api_key)])


def build_schema_view(run_query) -> dict:
    """Schema plus one count per label. Labels are backtick-quoted; the query text never includes user input."""
    schema = load_schema(run_query)
    counts = {}
    for label in schema["labels"]:
        rows = run_query(f"MATCH (n:`{label}`) RETURN count(n) AS n", {})
        counts[label] = int(rows[0]["n"]) if rows else 0
    return {"labels": schema["labels"], "relationships": schema["relationships"], "counts": counts}


@router.get("/neo4j/schema")
def neo4j_schema():
    try:
        return build_schema_view(patient_agent_common._neo4j_runner)
    except Exception as exc:  # Neo4j unreachable or query failed
        raise HTTPException(status_code=503, detail=f"Neo4j schema read failed: {exc}") from exc
