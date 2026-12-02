# VeriKnow AI – System Architecture

## 1. Overview
VeriKnow AI is organized as a modular monorepo with a FastAPI backend, SQLAlchemy relational persistence (PostgreSQL in production, in-memory SQLite under automated testing), Qdrant vector storage, a multi-step Agentic RAG workflow, Prometheus/JSON telemetry, and a React Analytics view.

## 2. Architecture Diagram

```mermaid
flowchart TD
    Client["Client / React UI"] -->|REST + Bearer JWT| API["FastAPI App (backend/app/main.py)"]

    API --> Auth["Auth & Audit Router (/api/auth)"]
    API --> Docs["Document Lifecycle (/api/documents)"]
    API --> Search["Hybrid Retrieval (/api/search, /api/rerank)"]
    API --> Agentic["Agentic RAG (/api/agentic/ask)"]
    API --> Metrics["Analytics (/metrics, /api/analytics/summary)"]

    Docs --> PyMuPDF["PDF Extractor (PyMuPDF)"]
    Docs --> PaddleOCR["OCR Extractor (PaddleOCR)"]
    Docs --> LangDetect["Language Detector (en / ur / ur-Latn)"]
    Docs --> Chunker["Chunker (fixed / sentence / recursive)"]
    Docs --> Embedder["Embedding Service (BGE-M3 / Hash Fallback)"]

    Embedder --> Qdrant["Vector DB (Qdrant)"]
    Docs --> Postgres["Relational DB (PostgreSQL / SQLite)"]
    Search --> Postgres
    Search --> Qdrant
    Agentic --> Search
```

## 3. Data Model Summary
- **organizations**: Tenant workspace isolation (`id`, `name`).
- **users**: Registered users with bcrypt password hashes and `role` (`admin`, `member`, `viewer`).
- **audit_logs**: Action logs for auth and document lifecycle events.
- **documents**: Document metadata (`checksum`, `language`, `doc_type`, `version`, `page_count`, `status`).
- **document_pages**: Extracted text per page (`document_id`, `page_number`, `text_content`).
- **document_chunks**: Chunked passages (`strategy`, `language`, `token_count`, `embedding_json`).

## 4. Retrieval & Verification Flow
1. **Lexical (BM25)**: Okapi BM25 over stored `DocumentChunk` records (`k1=1.5`, `b=0.75`).
2. **Semantic**: Cosine similarity in Qdrant (`veriknow_chunks` collection) with DB vector fallback.
3. **Hybrid Fusion**: Min-max score normalization combined with Reciprocal Rank Fusion (RRF).
4. **Reranking**: Cross-encoder (`BAAI/bge-reranker-base`) with stopword-aware lexical + semantic fallback.
5. **Agentic Verification**: Query normalization & language detection -> hybrid retrieval + rerank -> relevance threshold gate -> contradiction heuristic -> cited synthesis or explicit abstention.
