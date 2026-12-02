"""API endpoints for OCR extraction using PaddleOCR."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.auth import get_org_document_or_404
from ..services.ocr_extractor import extract_ocr

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/{doc_id}/ocr", status_code=status.HTTP_200_OK)
async def ocr_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        get_org_document_or_404(doc_id, db, current_user.organization_id)
        page_count = extract_ocr(doc_id, db)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"document_id": doc_id, "pages_ocr_processed": page_count}
