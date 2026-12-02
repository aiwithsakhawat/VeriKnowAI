"""API router for document chunking."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.auth import get_org_document_or_404
from ..services.chunker import ChunkStrategy, chunk_document

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/{doc_id}/chunk", status_code=status.HTTP_200_OK)
async def chunk_document_endpoint(
    doc_id: int,
    strategy: ChunkStrategy = Query("recursive"),
    chunk_size: int = Query(500, ge=50, le=8000),
    chunk_overlap: int = Query(50, ge=0, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Chunk all extracted pages for a document using the chosen strategy."""
    try:
        get_org_document_or_404(doc_id, db, current_user.organization_id)
        count = chunk_document(
            doc_id,
            db,
            strategy=strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except ValueError as exc:
        detail = str(exc)
        code = 400 if "chunk_" in detail or "strategy" in detail else 404
        raise HTTPException(status_code=code, detail=detail)
    return {
        "document_id": doc_id,
        "strategy": strategy,
        "chunks_created": count,
    }
