"""PDF text extraction and lightweight classification service using PyMuPDF."""

import json
from pathlib import Path

import fitz  # PyMuPDF
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models.document import Document
from ..models.document_page import DocumentPage


def classify_document_text(text: str, title: str = "") -> str:
    """Classify a document into a high-level category based on content keywords."""
    sample = f"{title}\n{text[:3000]}".lower()
    if any(k in sample for k in ("policy", "regulation", "compliance", "guideline", "handbook")):
        return "policy"
    if any(k in sample for k in ("agreement", "contract", "clause", "hereby", "jurisdiction")):
        return "legal"
    if any(k in sample for k in ("abstract", "methodology", "references", "arxiv", "experiment")):
        return "research"
    if any(k in sample for k in ("syllabus", "semester", "curriculum", "exam", "admission")):
        return "academic"
    return "general"


def extract_pages(document_id: int, db: Session) -> int:
    """Extract plain text per page from the PDF belonging to `document_id`."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document with id {document_id} not found")

    pdf_path = Path(settings.UPLOAD_DIR) / doc.filename
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found at {pdf_path}")

    combined_preview = []
    with fitz.open(str(pdf_path)) as pdf:
        page_count = pdf.page_count
        for page_number in range(page_count):
            page = pdf.load_page(page_number)
            text = page.get_text() or ""
            if len(combined_preview) < 3:
                combined_preview.append(text)

            existing_page = (
                db.query(DocumentPage)
                .filter(
                    DocumentPage.document_id == doc.id,
                    DocumentPage.page_number == page_number + 1,
                )
                .first()
            )
            if existing_page:
                existing_page.text_content = text
            else:
                db.add(
                    DocumentPage(
                        document_id=doc.id,
                        page_number=page_number + 1,
                        text_content=text,
                    )
                )

        pdf_meta = pdf.metadata or {}

    doc.page_count = page_count
    doc.doc_type = classify_document_text("\n".join(combined_preview), doc.title)
    existing_meta = json.loads(doc.metadata_json) if doc.metadata_json else {}
    existing_meta["pdf_metadata"] = {k: v for k, v in pdf_meta.items() if v}
    doc.metadata_json = json.dumps(existing_meta)
    doc.status = "extracted"
    db.commit()
    return page_count
