"""End-to-end tests for extraction, OCR, language detection, chunking, embedding, retrieval, reranking, agentic RAG, and analytics."""

import fitz
from unittest.mock import MagicMock

from ..services import ocr_extractor


def _build_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a real multi-page PDF binary in memory using PyMuPDF."""
    doc = fitz.open()
    for content in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), content)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _upload_sample_pdf(client, filename: str, pages_text: list[str]) -> int:
    pdf_bytes = _build_pdf_bytes(pages_text)
    res = client.post(
        "/api/documents/upload",
        files={"file": (filename, pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_full_rag_pipeline_and_analytics(client):
    pages = [
        (
            "University Academic Policy Handbook.\n\n"
            "Attendance Requirement: Students must maintain at least 75 percent attendance "
            "in every course to sit for the final examination. Medical exemptions require "
            "a signed doctor certificate submitted within seven days."
        ),
        (
            "Library Borrowing Policy.\n\n"
            "Undergraduate students may borrow up to 5 books for 14 days. Late returns "
            "incur a fine of 50 PKR per day."
        ),
    ]
    doc_id = _upload_sample_pdf(client, "academic_policy.pdf", pages)

    # 1. Extract pages
    ext = client.post(f"/api/documents/{doc_id}/extract")
    assert ext.status_code == 200
    assert ext.json()["pages_extracted"] == 2

    # 2. Detect language
    lang = client.post(f"/api/documents/{doc_id}/detect-language")
    assert lang.status_code == 200
    assert lang.json()["language"] == "en"

    # 3. Chunking (test all strategies)
    for strategy in ("fixed", "sentence", "recursive"):
        ch = client.post(
            f"/api/documents/{doc_id}/chunk",
            params={"strategy": strategy, "chunk_size": 220, "chunk_overlap": 30},
        )
        assert ch.status_code == 200
        assert ch.json()["chunks_created"] >= 2

    # 4. Embed & upsert vectors
    emb = client.post(f"/api/documents/{doc_id}/embed")
    assert emb.status_code == 200
    assert emb.json()["vectors_upserted"] >= 2

    # 5. Search (bm25, semantic, hybrid)
    for mode in ("bm25", "semantic", "hybrid"):
        srch = client.post(
            "/api/search",
            json={"query": "minimum attendance percentage for final examination", "mode": mode, "top_k": 5},
        )
        assert srch.status_code == 200
        body = srch.json()
        assert body["count"] >= 1
        assert "75" in body["results"][0]["text"]

    # 6. Rerank
    rr = client.post(
        "/api/rerank",
        json={"query": "library book borrowing limit", "top_k": 3},
    )
    assert rr.status_code == 200
    assert rr.json()["count"] >= 1
    assert "rerank_score" in rr.json()["results"][0]

    # 7. Agentic RAG - grounded answer
    ask_ok = client.post(
        "/api/agentic/ask",
        json={"query": "What is the minimum attendance requirement for final exams?"},
    )
    assert ask_ok.status_code == 200
    ans = ask_ok.json()
    assert ans["verified"] is True
    assert ans["abstained"] is False
    assert len(ans["citations"]) >= 1
    assert "75" in ans["answer"]

    # 8. Agentic RAG - unanswerable query should abstain
    ask_unknown = client.post(
        "/api/agentic/ask",
        json={"query": "What is the orbital velocity of Neptune around Jupiter?"},
    )
    assert ask_unknown.status_code == 200
    assert ask_unknown.json()["abstained"] is True
    assert ask_unknown.json()["verified"] is False

    # 9. Analytics & Prometheus metrics
    summary = client.get("/api/analytics/summary")
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["documents"]["total"] == 1
    assert s_data["pages_total"] == 2
    assert s_data["chunks_total"] >= 2

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "veriknow_documents_total" in metrics.text
    assert "veriknow_retrieval_latency_ms" in metrics.text


def test_language_detection_urdu_and_roman_urdu(client):
    ur_res = client.post(
        "/api/documents/detect-language/text",
        json={"text": "پاکستان کی جامعات میں امتحانات کے قواعد و ضوابط کیا ہیں؟"},
    )
    assert ur_res.status_code == 200
    assert ur_res.json()["language"] == "ur"

    roman_res = client.post(
        "/api/documents/detect-language/text",
        json={"text": "Aap ko university mein admission ke liye kya karna hai aur fees kitni hai?"},
    )
    assert roman_res.status_code == 200
    assert roman_res.json()["language"] == "ur-Latn"


def test_ocr_endpoint_with_mocked_engine(client, monkeypatch):
    doc_id = _upload_sample_pdf(client, "scanned.pdf", ["Scanned page placeholder"])

    fake_engine = MagicMock()
    fake_engine.ocr.return_value = [[([[0, 0], [10, 0], [10, 10], [0, 10]], ("OCR recognized text", 0.99))]]
    monkeypatch.setattr(ocr_extractor, "get_ocr_engine", lambda: fake_engine)

    res = client.post(f"/api/documents/{doc_id}/ocr")
    assert res.status_code == 200
    assert res.json()["pages_ocr_processed"] == 1
