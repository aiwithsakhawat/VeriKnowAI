"""Tests for JWT authentication, audit logging, and document re-indexing/versioning."""

import fitz


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_register_login_and_authenticated_upload(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123",
            "organization_name": "Acme Corp",
            "role": "admin",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    assert reg_data["access_token"]
    assert reg_data["role"] == "admin"

    # Login with registered credentials
    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Inspect /me
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Reject invalid token and bad password
    bad_me = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid-token"})
    assert bad_me.status_code == 401

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Upload with authenticated user and verify audit log
    up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("policy.pdf", _make_pdf_bytes("Retention policy 2026."), "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    assert client.post(f"/api/documents/{doc_id}/extract", headers=headers).status_code == 200
    reindex = client.post(
        f"/api/documents/{doc_id}/reindex",
        headers=headers,
        params={"strategy": "sentence", "chunk_size": 200, "chunk_overlap": 20},
    )
    assert reindex.status_code == 200
    assert reindex.json()["version"] == 2
    assert reindex.json()["vectors_upserted"] >= 1

    logs = client.get("/api/auth/audit-logs", headers=headers)
    assert logs.status_code == 200
    actions = [entry["action"] for entry in logs.json()]
    assert "user.register" in actions
    assert "user.login" in actions
    assert "document.upload" in actions
    assert "document.reindex" in actions


def test_cross_tenant_isolation_and_one_click_process(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "org_a@example.com",
            "password": "Password123",
            "organization_name": "Org Alpha",
        },
    ).json()
    headers_a = {"Authorization": f"Bearer {reg_a['access_token']}"}

    reg_b = client.post(
        "/api/auth/register",
        json={
            "email": "org_b@example.com",
            "password": "Password123",
            "organization_name": "Org Beta",
        },
    ).json()
    headers_b = {"Authorization": f"Bearer {reg_b['access_token']}"}

    up_a = client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={"file": ("alpha.pdf", _make_pdf_bytes("Alpha confidential tuition fee 9000 USD."), "application/pdf")},
    )
    assert up_a.status_code == 201
    doc_a = up_a.json()["id"]

    proc = client.post(f"/api/documents/{doc_a}/process", headers=headers_a)
    assert proc.status_code == 200
    assert proc.json()["status"] == "indexed"
    assert proc.json()["chunks_created"] >= 1

    # Org B cannot list, inspect, or search Org A's document
    assert client.get("/api/documents", headers=headers_b).json() == []
    assert client.get(f"/api/documents/{doc_a}", headers=headers_b).status_code == 404
    search_b = client.post("/api/search", headers=headers_b, json={"query": "tuition fee 9000"}).json()
    assert search_b["count"] == 0
