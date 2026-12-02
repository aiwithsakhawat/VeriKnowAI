# Software Requirements Specification (SRS) – VeriKnow AI

## 1. Purpose & Scope
VeriKnow AI provides organizations with verifiable, multilingual (English, Urdu, Roman-Urdu) document ingestion, indexing, hybrid search, and evidence-grounded question answering.

## 2. Functional Requirements

| ID | Requirement | Implemented Endpoint / Module |
|---|---|---|
| FR-1 | User registration, bcrypt + JWT login, RBAC roles, audit trail | `/api/auth/register`, `/api/auth/login`, `/api/auth/me`, `/api/auth/audit-logs` |
| FR-2 | PDF upload with MIME check, 50 MB limit, and SHA-256 deduplication | `POST /api/documents/upload` |
| FR-3 | PDF page text extraction, document classification, and PDF metadata capture | `POST /api/documents/{doc_id}/extract` |
| FR-4 | Scanned PDF OCR processing via PaddleOCR | `POST /api/documents/{doc_id}/ocr` |
| FR-5 | Multilingual language detection (`en`, `ur`, `ur-Latn`) | `POST /api/documents/{doc_id}/detect-language` |
| FR-6 | Configurable text chunking (`fixed`, `sentence`, `recursive`) | `POST /api/documents/{doc_id}/chunk` |
| FR-7 | Dense embedding generation & Qdrant indexing | `POST /api/documents/{doc_id}/embed` |
| FR-8 | Document versioning, re-indexing, and deletion | `POST /api/documents/{doc_id}/reindex`, `DELETE /api/documents/{doc_id}` |
| FR-9 | BM25, semantic, and hybrid retrieval + reranking | `POST /api/search`, `POST /api/rerank` |
| FR-10 | Agentic RAG QA with citations, contradiction flags, and abstention | `POST /api/agentic/ask` |
| FR-11 | Prometheus telemetry & dashboard analytics summary | `GET /metrics`, `GET /api/analytics/summary` |

## 3. Non-Functional Requirements
- **Determinism & Testability**: Core backend tests run cleanly in isolated SQLite `:memory:` + Qdrant `:memory:` without external API keys.
- **Security**: Passwords hashed with `bcrypt`; access tokens signed with `HS256` JWT; `ALLOW_DEV_AUTH_BYPASS` defaults to `false` outside testing/demo mode.
- **Observability**: Retrieval latency histograms, request verification counters, and corpus gauges exposed in Prometheus format.
- **API Documentation**: Full OpenAPI 3 schema exported at [openapi.json](file:///C:/Users/user/.gemini/antigravity/scratch/veriknow-ai/docs/api/openapi.json).
