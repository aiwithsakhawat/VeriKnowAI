"""API router for document language detection."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..services.auth import get_org_document_or_404
from ..services.lang_detect import detect_document_language, detect_text_language

router = APIRouter(prefix="/api/documents", tags=["documents"])


class TextLanguageRequest(BaseModel):
    text: str


@router.post("/{doc_id}/detect-language", status_code=status.HTTP_200_OK)
async def detect_language_for_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Detect and persist primary language for an extracted document."""
    try:
        get_org_document_or_404(doc_id, db, current_user.organization_id)
        return detect_document_language(doc_id, db)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/detect-language/text", status_code=status.HTTP_200_OK)
async def detect_language_for_text(payload: TextLanguageRequest):
    """Detect language for an arbitrary text snippet."""
    return detect_text_language(payload.text)
