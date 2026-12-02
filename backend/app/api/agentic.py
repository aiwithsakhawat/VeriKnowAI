"""API router for the agentic RAG question-answering workflow."""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..agents.rag_workflow import run_agentic_rag
from ..api.auth_stub import User, get_current_user
from ..db import get_db

router = APIRouter(prefix="/api/agentic", tags=["agentic"])


class AgenticAskRequest(BaseModel):
    query: str = Field(..., min_length=1)
    document_id: Optional[int] = None
    top_k: int = Field(5, ge=1, le=20)


@router.post("/ask")
async def ask_agentic(
    payload: AgenticAskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Answer a natural-language question with citations and evidence verification."""
    return run_agentic_rag(
        db,
        query=payload.query,
        document_id=payload.document_id,
        organization_id=current_user.organization_id,
        top_k=payload.top_k,
    )
