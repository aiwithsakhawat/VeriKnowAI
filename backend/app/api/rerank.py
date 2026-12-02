"""API router for reranking retrieved passages."""

from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.reranker import rerank_passages
from ..services.retrieval import hybrid_search

router = APIRouter(prefix="/api", tags=["rerank"])


class RerankCandidate(BaseModel):
    chunk_id: Optional[int] = None
    document_id: Optional[int] = None
    page_number: Optional[int] = None
    text: str
    score: float = 0.0


class RerankRequest(BaseModel):
    query: str = Field(..., min_length=1)
    passages: Optional[List[RerankCandidate]] = None
    top_k: int = Field(5, ge=1, le=50)
    document_id: Optional[int] = None


@router.post("/rerank")
async def rerank_endpoint(
    payload: RerankRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rerank provided passages or retrieve top hybrid hits first and rerank them."""
    if payload.passages is not None:
        candidates = [p.model_dump() for p in payload.passages]
    else:
        candidates = hybrid_search(
            db,
            query=payload.query,
            top_k=max(payload.top_k * 3, 15),
            document_id=payload.document_id,
            organization_id=current_user.organization_id,
        )

    reranked = rerank_passages(payload.query, candidates, top_k=payload.top_k)
    return {"query": payload.query, "count": len(reranked), "results": reranked}
