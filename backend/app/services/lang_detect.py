"""Language detection service supporting English, Urdu, and Roman-Urdu."""

import re
from typing import Dict
from sqlalchemy.orm import Session

from ..models.document import Document
from ..models.document_page import DocumentPage

# Unicode range covering Arabic/Urdu script characters
_URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+")

_ROMAN_URDU_MARKERS = {
    "kya", "hai", "hain", "nahi", "aur", "mein", "karna", "ke", "ki", "ko",
    "se", "ka", "hum", "aap", "yeh", "woh", "kaise", "kyun", "par", "lekin",
}
_ENGLISH_MARKERS = {
    "the", "is", "are", "and", "of", "to", "in", "for", "with", "that",
    "this", "from", "by", "on", "as", "an", "be", "or", "which", "what",
}


def detect_text_language(text: str) -> Dict[str, object]:
    """Detect primary ISO-639-1 language code (`en`, `ur`, `ur-Latn`, or `unknown`)."""
    cleaned = (text or "").strip()
    if not cleaned:
        return {"language": "unknown", "confidence": 0.0, "urdu_ratio": 0.0}

    urdu_chars = len(_URDU_SCRIPT_RE.findall(cleaned))
    latin_words = [w.lower() for w in _LATIN_WORD_RE.findall(cleaned)]
    latin_chars = sum(len(w) for w in latin_words)
    total_alpha = urdu_chars + latin_chars

    if total_alpha == 0:
        return {"language": "unknown", "confidence": 0.0, "urdu_ratio": 0.0}

    urdu_ratio = urdu_chars / total_alpha
    if urdu_ratio >= 0.3:
        return {
            "language": "ur",
            "confidence": round(min(1.0, 0.6 + urdu_ratio * 0.4), 3),
            "urdu_ratio": round(urdu_ratio, 3),
        }

    if latin_words:
        roman_hits = sum(1 for w in latin_words if w in _ROMAN_URDU_MARKERS)
        en_hits = sum(1 for w in latin_words if w in _ENGLISH_MARKERS)
        if roman_hits >= 2 and roman_hits > en_hits:
            return {
                "language": "ur-Latn",
                "confidence": round(min(0.95, 0.55 + roman_hits / max(len(latin_words), 1)), 3),
                "urdu_ratio": round(urdu_ratio, 3),
            }
        return {
            "language": "en",
            "confidence": round(min(1.0, 0.7 + en_hits / max(len(latin_words), 1) * 0.3), 3),
            "urdu_ratio": round(urdu_ratio, 3),
        }

    return {"language": "unknown", "confidence": 0.2, "urdu_ratio": round(urdu_ratio, 3)}


def detect_document_language(document_id: int, db: Session) -> Dict[str, object]:
    """Detect and persist the language of a document from its extracted pages."""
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

    combined_text = "\n".join(p.text_content for p in pages if p.text_content)
    result = detect_text_language(combined_text)
    doc.language = str(result["language"])
    db.commit()
    return {"document_id": document_id, **result}
