"""Tests for document upload, listing, inspection, and deletion."""

from pathlib import Path
from ..core.config import settings


def create_minimal_pdf(label: str = "Hello") -> bytes:
    """Create a valid minimal 1-page PDF containing distinct bytes."""
    body = f"BT /F1 12 Tf 72 720 Td ({label}) Tj ET"
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R >>\nendobj\n"
        + f"4 0 obj\n<< /Length {len(body)} >>\nstream\n{body}\nendstream\nendobj\n".encode()
        + b"xref\n0 5\n0000000000 65535 f \n0000000010 00000 n \n0000000060 00000 n \n0000000117 00000 n \n0000000200 00000 n \n"
        b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n260\n%%EOF"
    )


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_successful_upload_and_listing(client):
    pdf_bytes = create_minimal_pdf("UploadTest")
    response = client.post(
        "/api/documents/upload",
        files={"file": ("test.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["id"], int)
    assert data["filename"].endswith(".pdf")
    assert len(data["checksum"]) == 64
    assert data["status"] == "uploaded"
    assert (Path(settings.UPLOAD_DIR) / data["filename"]).exists()

    listed = client.get("/api/documents")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    detail = client.get(f"/api/documents/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == data["id"]


def test_reject_non_pdf(client):
    response = client.post(
        "/api/documents/upload",
        files={"file": ("test.txt", b"Just some text", "text/plain")},
    )
    assert response.status_code == 400
    assert "Only PDF files are supported" in response.json()["detail"]


def test_size_limit_enforced(client):
    sample = create_minimal_pdf("Big")
    oversized = sample * (50 * 1024 * 1024 // len(sample) + 1)
    response = client.post(
        "/api/documents/upload",
        files={"file": ("big.pdf", oversized, "application/pdf")},
    )
    assert response.status_code == 400
    assert "File size exceeds 50 MB limit" in response.json()["detail"]


def test_duplicate_detection(client):
    pdf_bytes = create_minimal_pdf("DuplicateCheck")
    first = client.post(
        "/api/documents/upload",
        files={"file": ("dup.pdf", pdf_bytes, "application/pdf")},
    )
    assert first.status_code == 201

    second = client.post(
        "/api/documents/upload",
        files={"file": ("dup2.pdf", pdf_bytes, "application/pdf")},
    )
    assert second.status_code == 400
    assert "already uploaded" in second.json()["detail"]


def test_delete_document(client):
    pdf_bytes = create_minimal_pdf("DeleteMe")
    uploaded = client.post(
        "/api/documents/upload",
        files={"file": ("del.pdf", pdf_bytes, "application/pdf")},
    ).json()
    doc_id = uploaded["id"]

    res = client.delete(f"/api/documents/{doc_id}")
    assert res.status_code == 200
    assert res.json()["deleted"] is True

    missing = client.get(f"/api/documents/{doc_id}")
    assert missing.status_code == 404
