"""API endpoints for PDF text extraction."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.auth import get_org_document_or_404
from ..services.pdf_extractor import extract_pages

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/{doc_id}/extract", status_code=status.HTTP_200_OK)
async def extract_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        get_org_document_or_404(doc_id, db, current_user.organization_id)
        page_count = extract_pages(doc_id, db)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"document_id": doc_id, "pages_extracted": page_count}
