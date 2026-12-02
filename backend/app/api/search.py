"""API router for BM25, semantic, and hybrid retrieval."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.retrieval import bm25_search, hybrid_search, semantic_search

router = APIRouter(prefix="/api", tags=["search"])

SearchMode = Literal["bm25", "semantic", "hybrid"]


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    mode: SearchMode = "hybrid"
    top_k: int = Field(10, ge=1, le=100)
    document_id: Optional[int] = None
    language: Optional[str] = None


def _execute_search(
    db: Session,
    query: str,
    mode: SearchMode,
    top_k: int,
    document_id: Optional[int],
    language: Optional[str],
    organization_id: int,
):
    if mode == "bm25":
        return bm25_search(
            db, query, top_k=top_k, document_id=document_id, language=language, organization_id=organization_id
        )
    if mode == "semantic":
        return semantic_search(
            db, query, top_k=top_k, document_id=document_id, language=language, organization_id=organization_id
        )
    return hybrid_search(
        db, query, top_k=top_k, document_id=document_id, language=language, organization_id=organization_id
    )


@router.post("/search")
async def search_post(
    payload: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Execute organization-scoped retrieval using BM25, semantic, or hybrid mode."""
    results = _execute_search(
        db,
        query=payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        document_id=payload.document_id,
        language=payload.language,
        organization_id=current_user.organization_id,
    )
    return {"query": payload.query, "mode": payload.mode, "count": len(results), "results": results}


@router.get("/search")
async def search_get(
    q: str = Query(..., min_length=1),
    mode: SearchMode = Query("hybrid"),
    top_k: int = Query(10, ge=1, le=100),
    document_id: Optional[int] = Query(None),
    language: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """GET convenience endpoint for retrieval queries."""
    results = _execute_search(
        db,
        query=q,
        mode=mode,
        top_k=top_k,
        document_id=document_id,
        language=language,
        organization_id=current_user.organization_id,
    )
    return {"query": q, "mode": mode, "count": len(results), "results": results}
