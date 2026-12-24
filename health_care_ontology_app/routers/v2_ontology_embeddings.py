from fastapi import APIRouter, Depends, HTTPException, Query

from core.auth import verify_api_key
from services.embedding_sync_v2 import run_sync_v2, status_v2

router = APIRouter(
    prefix="/v2/embedding",
    tags=["v2 embeddings"],
    dependencies=[Depends(verify_api_key)],
)


@router.get("/status")
def get_status_v2():
    try:
        return status_v2()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"v2 ontology embedding status unavailable: {type(exc).__name__}",
        )


@router.post("/sync")
def sync_v2(force: bool = Query(False, description="Re-embed every class")):
    try:
        return run_sync_v2(force=force)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"v2 ontology embedding sync failed: {type(exc).__name__}",
        )
