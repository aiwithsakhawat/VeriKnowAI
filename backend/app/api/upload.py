"""FastAPI router for document upload, listing, inspection, and deletion."""

import hashlib
import json
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..core.config import settings
from ..db import get_db
from ..models.document import Document
from ..schemas.document import DocumentCreateResponse, DocumentDetailResponse
from ..services.auth import log_audit_event
from ..services.chunker import ChunkStrategy, chunk_document
from ..services.embedding import delete_document_vectors, upsert_chunk_embeddings
from ..services.lang_detect import detect_document_language
from ..services.pdf_extractor import extract_pages

router = APIRouter(prefix="/api/documents", tags=["documents"])

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


def get_upload_dir() -> Path:
    """Return the configured upload directory, ensuring it exists."""
    upload_dir = Path(settings.UPLOAD_DIR) if getattr(settings, "UPLOAD_DIR", None) else Path("uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def compute_checksum_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest for raw file bytes."""
    return hashlib.sha256(data).hexdigest()


@router.post("/upload", response_model=DocumentCreateResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a PDF document after validating MIME type, size, and duplicate checksum."""
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File size exceeds 50 MB limit.")

    checksum = compute_checksum_bytes(contents)
    existing = db.query(Document).filter(Document.checksum == checksum).first()
    if existing:
        raise HTTPException(status_code=400, detail="Document with identical content already uploaded.")

    upload_dir = get_upload_dir()
    safe_name = Path(file.filename or "document.pdf").name
    final_path = upload_dir / safe_name
    if final_path.exists():
        stem = Path(safe_name).stem
        suffix = Path(safe_name).suffix or ".pdf"
        final_path = upload_dir / f"{stem}_{uuid.uuid4().hex[:8]}{suffix}"

    with open(final_path, "wb") as out_file:
        out_file.write(contents)

    metadata = {"size_bytes": len(contents), "original_filename": safe_name}
    doc = Document(
        title=Path(safe_name).stem,
        filename=final_path.name,
        checksum=checksum,
        owner_id=current_user.id,
        organization_id=current_user.organization_id,
        language=None,
        status="uploaded",
        metadata_json=json.dumps(metadata),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    log_audit_event(
        db,
        action="document.upload",
        target_type="document",
        target_id=str(doc.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details=f"Uploaded {doc.filename}",
    )

    return DocumentCreateResponse(
        id=doc.id,
        filename=doc.filename,
        checksum=doc.checksum,
        status=doc.status,
    )


@router.get("", response_model=List[DocumentDetailResponse])
async def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List documents belonging to the current user's organization, newest first."""
    return (
        db.query(Document)
        .filter(Document.organization_id == current_user.organization_id)
        .order_by(Document.id.desc())
        .all()
    )


@router.get("/{doc_id}", response_model=DocumentDetailResponse)
async def get_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve metadata and processing status for a single organization-scoped document."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == doc_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document with id {doc_id} not found")
    return doc


@router.post("/{doc_id}/process", status_code=status.HTTP_200_OK)
async def process_document_pipeline(
    doc_id: int,
    strategy: ChunkStrategy = Query("recursive"),
    chunk_size: int = Query(500, ge=50, le=8000),
    chunk_overlap: int = Query(50, ge=0, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the full ingestion pipeline (extract -> language -> chunk -> embed) in one request."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == doc_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document with id {doc_id} not found")

    try:
        pages_extracted = extract_pages(doc_id, db)
        lang_result = detect_document_language(doc_id, db)
        chunks_created = chunk_document(
            doc_id, db, strategy=strategy, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        vectors_upserted = upsert_chunk_embeddings(doc_id, db)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit_event(
        db,
        action="document.process",
        target_type="document",
        target_id=str(doc_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details=f"Processed {pages_extracted} pages, {chunks_created} chunks, lang={lang_result['language']}",
    )

    return {
        "document_id": doc_id,
        "pages_extracted": pages_extracted,
        "language": lang_result["language"],
        "chunks_created": chunks_created,
        "vectors_upserted": vectors_upserted,
        "status": "indexed",
    }


@router.post("/{doc_id}/reindex", status_code=status.HTTP_200_OK)
async def reindex_document(
    doc_id: int,
    strategy: ChunkStrategy = Query("recursive"),
    chunk_size: int = Query(500, ge=50, le=8000),
    chunk_overlap: int = Query(50, ge=0, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Re-chunk and re-index an existing document, incrementing its version."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == doc_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document with id {doc_id} not found")

    try:
        delete_document_vectors(doc_id)
    except Exception:
        pass

    try:
        chunks_created = chunk_document(
            doc_id, db, strategy=strategy, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        vectors_upserted = upsert_chunk_embeddings(doc_id, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    doc.version += 1
    db.commit()
    db.refresh(doc)

    log_audit_event(
        db,
        action="document.reindex",
        target_type="document",
        target_id=str(doc.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details=f"Re-indexed version {doc.version} ({chunks_created} chunks)",
    )

    return {
        "document_id": doc_id,
        "version": doc.version,
        "chunks_created": chunks_created,
        "vectors_upserted": vectors_upserted,
    }


@router.delete("/{doc_id}", status_code=status.HTTP_200_OK)
async def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a document, its DB pages/chunks, its stored file, and its vector points."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == doc_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document with id {doc_id} not found")

    try:
        delete_document_vectors(doc_id)
    except Exception:
        pass

    file_path = get_upload_dir() / doc.filename
    if file_path.exists():
        file_path.unlink()

    db.delete(doc)
    db.commit()

    log_audit_event(
        db,
        action="document.delete",
        target_type="document",
        target_id=str(doc_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
    )
    return {"deleted": True, "document_id": doc_id}
