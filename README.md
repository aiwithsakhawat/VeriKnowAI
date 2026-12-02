# VeriKnow AI

**Enterprise-grade, multilingual, evidence-grounded knowledge-intelligence platform**

VeriKnow AI transforms unstructured PDF documents (English, Urdu, and Roman-Urdu) into searchable, chunked, vector-indexed knowledge and serves evidence-grounded answers with source citations, contradiction flags, and abstention guarantees.

## Repository Structure

```text
veriknow-ai/
├── backend/
│   └── app/
│       ├── agents/         # Multi-step agentic RAG workflow
│       ├── analytics/      # Prometheus metrics (/metrics) & JSON summary
│       ├── api/            # FastAPI routers (upload, extract, ocr, language, chunk, embed, search, rerank, agentic)
│       ├── core/           # Pydantic Settings configuration
│       ├── evaluation/     # IR benchmark runner (Recall@K, Precision@K, MRR, NDCG@K)
│       ├── models/         # SQLAlchemy ORM models (Document, DocumentPage, DocumentChunk)
│       ├── schemas/        # Pydantic request/response schemas
│       ├── services/       # Extraction, OCR, language detection, chunking, embeddings, retrieval, reranking
│       ├── tests/          # Pytest integration & unit test suite
│       ├── db.py           # SQLAlchemy engine & session management
│       └── main.py         # FastAPI entry point
├── datasets/
│   └── evaluation/         # Retrieval evaluation benchmark & sample corpus
├── docs/
│   ├── api/                # Generated OpenAPI schema
│   └── evaluation/         # Retrieval benchmark report
├── frontend/
│   └── app/pages/          # React/TypeScript Analytics dashboard view
├── infrastructure/
│   └── docker/             # Dockerfile.backend & docker-compose.yml (Postgres, Qdrant, Backend)
├── .github/workflows/      # GitHub Actions CI workflow
├── .env.example            # Environment variable template
├── requirements.txt        # Core backend dependencies
└── requirements-ml.txt     # Optional PaddleOCR / SentenceTransformers / LangGraph packages
```

## Quick Start (One-Command Local Run on Windows)

```powershell
# Build frontend once (if updating UI)
cd frontend
npm.cmd install
npm.cmd run build
cd ..

# Launch full-stack app (FastAPI + React UI at http://127.0.0.1:8000)
.\run_local.ps1
```

Then open:
- **Web UI**: `http://127.0.0.1:8000`
- **Swagger API Docs**: `http://127.0.0.1:8000/docs`
- **Prometheus Metrics**: `http://127.0.0.1:8000/metrics`

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose -f infrastructure/docker/docker-compose.yml up --build
```

Services:
- FastAPI Backend & Swagger UI: `http://localhost:8000/docs`
- Health Check: `GET http://localhost:8000/health`
- Prometheus Metrics: `GET http://localhost:8000/metrics`
- Qdrant Vector DB: `http://localhost:6333`

## End-to-End API Pipeline

1. **Upload PDF**: `POST /api/documents/upload` (SHA-256 deduplication, 50 MB cap)
2. **Extract Text**: `POST /api/documents/{doc_id}/extract` (PyMuPDF + doc classification)
3. **OCR (Scanned PDFs)**: `POST /api/documents/{doc_id}/ocr` (PaddleOCR; requires `requirements-ml.txt`)
4. **Detect Language**: `POST /api/documents/{doc_id}/detect-language` (`en`, `ur`, `ur-Latn`)
5. **Chunk Text**: `POST /api/documents/{doc_id}/chunk?strategy=recursive&chunk_size=500&chunk_overlap=50`
6. **Embed & Index**: `POST /api/documents/{doc_id}/embed`
7. **Retrieve**: `POST /api/search` (`mode`: `bm25`, `semantic`, or `hybrid`)
8. **Rerank**: `POST /api/rerank`
9. **Agentic RAG QA**: `POST /api/agentic/ask`
10. **Analytics Summary**: `GET /api/analytics/summary`

## Running Tests & Retrieval Evaluation

```powershell
# Run full test suite (uses isolated in-memory SQLite + Qdrant)
pytest backend/app/tests -v

# Run self-contained retrieval evaluation benchmark
python -m backend.app.evaluation.retrieval_eval --bench datasets/evaluation/benchmark.jsonl --top_k 5 --demo
```
