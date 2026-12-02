"""Configurable text chunking service (fixed, sentence, recursive)."""

import re
from typing import List, Literal
from sqlalchemy.orm import Session

from ..models.document import Document
from ..models.document_chunk import DocumentChunk
from ..models.document_page import DocumentPage
from .lang_detect import detect_text_language

ChunkStrategy = Literal["fixed", "sentence", "recursive"]


def _split_fixed(text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
    step = max(1, chunk_size - chunk_overlap)
    chunks = []
    for start in range(0, len(text), step):
        piece = text[start : start + chunk_size].strip()
        if piece:
            chunks.append(piece)
        if start + chunk_size >= len(text):
            break
    return chunks


def _split_sentence(text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?۔\n])\s+", text) if s.strip()]
    if not sentences:
        return []
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for sent in sentences:
        if len(sent) > chunk_size and not current:
            chunks.extend(_split_fixed(sent, chunk_size, chunk_overlap))
            continue
        if current and current_len + len(sent) + 1 > chunk_size:
            chunks.append(" ".join(current))
            # Retain trailing sentences for overlap
            overlap_buf: List[str] = []
            overlap_len = 0
            for prev in reversed(current):
                if overlap_len + len(prev) + 1 <= chunk_overlap:
                    overlap_buf.insert(0, prev)
                    overlap_len += len(prev) + 1
                else:
                    break
            current = overlap_buf
            current_len = sum(len(x) + 1 for x in current)
        current.append(sent)
        current_len += len(sent) + 1

    if current:
        chunks.append(" ".join(current))
    return chunks


def _split_recursive(text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        return []
    chunks: List[str] = []
    buf = ""
    for para in paragraphs:
        if len(para) > chunk_size:
            if buf:
                chunks.append(buf.strip())
                buf = ""
            chunks.extend(_split_sentence(para, chunk_size, chunk_overlap))
            continue
        candidate = f"{buf}\n\n{para}".strip() if buf else para
        if len(candidate) <= chunk_size:
            buf = candidate
        else:
            if buf:
                chunks.append(buf.strip())
            tail = buf[-chunk_overlap:] if chunk_overlap > 0 and len(buf) > chunk_overlap else ""
            buf = f"{tail} {para}".strip() if tail else para
    if buf:
        chunks.append(buf.strip())
    return chunks


def split_text(
    text: str,
    strategy: ChunkStrategy = "recursive",
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> List[str]:
    """Split text using the requested chunking strategy."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    if strategy == "fixed":
        return _split_fixed(cleaned, chunk_size, chunk_overlap)
    if strategy == "sentence":
        return _split_sentence(cleaned, chunk_size, chunk_overlap)
    if strategy == "recursive":
        return _split_recursive(cleaned, chunk_size, chunk_overlap)
    raise ValueError(f"Unsupported chunking strategy: {strategy}")


def chunk_document(
    document_id: int,
    db: Session,
    strategy: ChunkStrategy = "recursive",
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> int:
    """Create and persist chunks for all extracted pages of a document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document with id {document_id} not found")

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    if not pages:
        raise ValueError(f"No extracted pages found for document {document_id}")

    # Replace existing chunks to support clean re-chunking
    db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete()

    created = 0
    for page in pages:
        pieces = split_text(
            page.text_content,
            strategy=strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        for piece in pieces:
            lang_info = detect_text_language(piece)
            chunk_rec = DocumentChunk(
                document_id=doc.id,
                page_number=page.page_number,
                chunk_index=created,
                text_content=piece,
                strategy=strategy,
                language=doc.language or str(lang_info["language"]),
                token_count=len(piece.split()),
            )
            db.add(chunk_rec)
            created += 1

    doc.status = "chunked"
    db.commit()
    return created
