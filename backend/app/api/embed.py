"""API router for document embedding and indexing."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.auth import get_org_document_or_404
from ..services.embedding import upsert_chunk_embeddings

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/{doc_id}/embed", status_code=status.HTTP_200_OK)
async def embed_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate embeddings for a document's chunks and index them in Qdrant."""
    try:
        get_org_document_or_404(doc_id, db, current_user.organization_id)
        count = upsert_chunk_embeddings(doc_id, db)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"document_id": doc_id, "vectors_upserted": count}
