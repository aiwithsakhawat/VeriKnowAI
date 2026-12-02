"""OCR extraction service using PaddleOCR with lazy initialization."""

from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF for rendering pages
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models.document import Document
from ..models.document_page import DocumentPage

_ocr_engine: Optional[object] = None


def get_ocr_engine():
    """Lazily initialize PaddleOCR so module import does not download models."""
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise RuntimeError(
                "paddleocr is not installed. Install optional OCR dependencies to run OCR."
            ) from exc
        _ocr_engine = PaddleOCR(lang="en", use_gpu=False)
    return _ocr_engine


def extract_ocr(document_id: int, db: Session) -> int:
    """Run OCR on a PDF document and store page text results."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document with id {document_id} not found")

    pdf_path = Path(settings.UPLOAD_DIR) / doc.filename
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found at {pdf_path}")

    engine = get_ocr_engine()

    with fitz.open(str(pdf_path)) as pdf:
        page_count = pdf.page_count
        for page_number in range(page_count):
            page = pdf.load_page(page_number)
            pix = page.get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            ocr_result = engine.ocr(img_bytes, cls=False)
            text = (
                "\n".join([line[1][0] for line in ocr_result[0]])
                if ocr_result and ocr_result[0]
                else ""
            )
            page_rec = (
                db.query(DocumentPage)
                .filter(
                    DocumentPage.document_id == doc.id,
                    DocumentPage.page_number == page_number + 1,
                )
                .first()
            )
            if page_rec:
                page_rec.text_content = text
            else:
                db.add(
                    DocumentPage(
                        document_id=doc.id,
                        page_number=page_number + 1,
                        text_content=text,
                    )
                )
        doc.page_count = page_count
        doc.status = "ocr_extracted"
        db.commit()
    return page_count
