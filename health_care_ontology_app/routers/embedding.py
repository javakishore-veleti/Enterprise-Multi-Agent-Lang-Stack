from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from core.auth import verify_api_key
from core.dependencies import get_embedding_service
from services.embedding_sync_log import list_sync_runs, record_sync_run, utc_now_iso

router = APIRouter(prefix="/embedding", tags=["Embeddings"], dependencies=[Depends(verify_api_key)])


@router.post("/sync")
def embedding_sync(
    force: bool = Query(
        False,
        description="If false (default), skip concepts that already have embeddings",
    ),
):
    started_at = utc_now_iso()
    started = datetime.now(timezone.utc)
    mode = "full" if force else "incremental"

    def _duration() -> float:
        return round((datetime.now(timezone.utc) - started).total_seconds(), 2)

    try:
        result = get_embedding_service().synchronize_embeddings(
            incremental=not force
        )
    except Exception as e:
        record_sync_run({
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "duration_seconds": _duration(),
            "mode": mode,
            "status": "error",
            "total_documents": None,
            "processed": 0,
            "failed": 0,
            "skipped": 0,
            "error": str(e),
        })
        raise HTTPException(status_code=503, detail=str(e))

    status = "success" if result["failed"] == 0 else "completed_with_errors"
    run = record_sync_run({
        "started_at": started_at,
        "finished_at": utc_now_iso(),
        "duration_seconds": _duration(),
        "mode": mode,
        "status": status,
        "total_documents": result.get("total_documents"),
        "processed": result["successful"],
        "failed": result["failed"],
        "skipped": result.get("skipped", 0),
        "error": None,
    })
    return {
        "sync_id": run["id"],
        "status": status,
        "processed": result["successful"],
        "failed": result["failed"],
        "skipped": result.get("skipped", 0),
        "incremental": result.get("incremental", True),
        "duration_seconds": run["duration_seconds"],
    }


@router.get("/sync/log")
def embedding_sync_log(limit: int = Query(50, ge=1, le=500)):
    """Recent embedding sync runs, newest first."""
    return {"runs": list_sync_runs(limit=limit)}


@router.get("/health")
def embedding_health():
    try:
        health = get_embedding_service().health()
        if health.get("status") != "healthy":
            raise HTTPException(
                status_code=503,
                detail=health.get("error", "Embedding service unhealthy"),
            )
        return {
            "status": health["status"],
            "model": health["model"],
            "dimensions": health["dimensions"],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/search")
def embedding_search(
    query: str = Query(..., description="Semantic search over ontology concepts"),
    top_k: int = Query(5, ge=1, le=100),
):
    try:
        response = get_embedding_service().handle_search_request(
            query=query,
            top_k=top_k,
        )
        if response.get("status") == "error":
            raise HTTPException(
                status_code=503,
                detail=response.get("error", "Search failed"),
            )
        return response["results"]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/similar/{concept}")
def embedding_similar(
    concept: str,
    top_k: int = Query(5, ge=1, le=100),
):
    try:
        return get_embedding_service().find_similar_concepts(
            node_name=concept,
            top_k=top_k,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))
