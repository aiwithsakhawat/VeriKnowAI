"""Retrieval service implementing BM25, semantic vector search, and hybrid fusion."""

import json
import math
import re
import time
from collections import Counter
from typing import Dict, List, Optional

from qdrant_client.models import FieldCondition, Filter, MatchValue
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models.document import Document
from ..models.document_chunk import DocumentChunk
from .embedding import embed_texts, get_qdrant_client

_WORD_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")


def _tokenize(text: str) -> List[str]:
    return _WORD_RE.findall((text or "").lower())


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _filtered_chunks(
    db: Session,
    document_id: Optional[int] = None,
    language: Optional[str] = None,
    organization_id: Optional[int] = None,
) -> List[DocumentChunk]:
    query = db.query(DocumentChunk)
    if organization_id is not None:
        query = query.join(Document, DocumentChunk.document_id == Document.id).filter(
            Document.organization_id == organization_id
        )
    if document_id is not None:
        query = query.filter(DocumentChunk.document_id == document_id)
    if language is not None:
        query = query.filter(DocumentChunk.language == language)
    return query.all()


def bm25_search(
    db: Session,
    query: str,
    top_k: int = 10,
    document_id: Optional[int] = None,
    language: Optional[str] = None,
    organization_id: Optional[int] = None,
    k1: float = 1.5,
    b: float = 0.75,
) -> List[Dict]:
    """Perform Okapi BM25 lexical search over persisted document chunks."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    chunks = _filtered_chunks(
        db, document_id=document_id, language=language, organization_id=organization_id
    )
    if not chunks:
        return []

    docs_tokens = [_tokenize(c.text_content) for c in chunks]
    n_docs = len(docs_tokens)
    avgdl = sum(len(dt) for dt in docs_tokens) / max(n_docs, 1)

    df: Counter = Counter()
    for dt in docs_tokens:
        for term in set(dt):
            df[term] += 1

    scored: List[Dict] = []
    for chunk, dt in zip(chunks, docs_tokens):
        if not dt:
            continue
        tf = Counter(dt)
        dl = len(dt)
        score = 0.0
        for term in q_tokens:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(avgdl, 1e-9)))
            score += idf * (freq * (k1 + 1.0)) / max(denom, 1e-9)

        if score > 0.0:
            scored.append(
                {
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "page_number": chunk.page_number,
                    "language": chunk.language,
                    "text": chunk.text_content,
                    "score": round(score, 6),
                }
            )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def semantic_search(
    db: Session,
    query: str,
    top_k: int = 10,
    document_id: Optional[int] = None,
    language: Optional[str] = None,
    organization_id: Optional[int] = None,
) -> List[Dict]:
    """Perform dense vector search via Qdrant, falling back to stored chunk vectors."""
    if not (query or "").strip():
        return []

    query_vec = embed_texts([query])[0]
    if not any(query_vec):
        return []

    allowed_doc_ids = None
    if organization_id is not None:
        allowed_doc_ids = {
            row[0]
            for row in db.query(Document.id)
            .filter(Document.organization_id == organization_id)
            .all()
        }
        if not allowed_doc_ids:
            return []

    try:
        client = get_qdrant_client()
        existing = [c.name for c in client.get_collections().collections]
        if settings.QDRANT_COLLECTION in existing:
            conditions = []
            if document_id is not None:
                conditions.append(
                    FieldCondition(key="document_id", match=MatchValue(value=document_id))
                )
            if language is not None:
                conditions.append(
                    FieldCondition(key="language", match=MatchValue(value=language))
                )
            q_filter = Filter(must=conditions) if conditions else None
            fetch_limit = top_k * 3 if allowed_doc_ids is not None else top_k
            response = client.query_points(
                collection_name=settings.QDRANT_COLLECTION,
                query=query_vec,
                query_filter=q_filter,
                limit=fetch_limit,
            )
            points = response.points if hasattr(response, "points") else response
            if allowed_doc_ids is not None:
                points = [pt for pt in points if pt.payload.get("document_id") in allowed_doc_ids]
            if points:
                return [
                    {
                        "chunk_id": int(pt.id),
                        "document_id": pt.payload.get("document_id"),
                        "page_number": pt.payload.get("page_number"),
                        "language": pt.payload.get("language"),
                        "text": pt.payload.get("text", ""),
                        "score": round(float(pt.score), 6),
                    }
                    for pt in points[:top_k]
                ]
    except Exception:
        pass

    # Fallback: cosine similarity over persisted embedding_json
    chunks = _filtered_chunks(
        db, document_id=document_id, language=language, organization_id=organization_id
    )
    scored: List[Dict] = []
    for chunk in chunks:
        if not chunk.embedding_json:
            continue
        vec = json.loads(chunk.embedding_json)
        sim = _cosine_similarity(query_vec, vec)
        scored.append(
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "page_number": chunk.page_number,
                "language": chunk.language,
                "text": chunk.text_content,
                "score": round(sim, 6),
            }
        )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def _normalize_scores(items: List[Dict]) -> Dict[int, float]:
    if not items:
        return {}
    scores = [it["score"] for it in items]
    max_s = max(scores)
    min_s = min(scores)
    span = max_s - min_s
    if span <= 1e-12:
        return {it["chunk_id"]: 1.0 if max_s > 0 else 0.0 for it in items}
    return {it["chunk_id"]: (it["score"] - min_s) / span for it in items}


def hybrid_search(
    db: Session,
    query: str,
    top_k: int = 10,
    document_id: Optional[int] = None,
    language: Optional[str] = None,
    organization_id: Optional[int] = None,
    alpha: float = 0.5,
) -> List[Dict]:
    """Fuse BM25 and semantic retrieval using normalized scores + RRF tie-breaker."""
    start = time.perf_counter()
    pool_k = max(top_k * 2, 20)
    bm25_hits = bm25_search(
        db,
        query,
        top_k=pool_k,
        document_id=document_id,
        language=language,
        organization_id=organization_id,
    )
    sem_hits = semantic_search(
        db,
        query,
        top_k=pool_k,
        document_id=document_id,
        language=language,
        organization_id=organization_id,
    )

    bm25_norm = _normalize_scores(bm25_hits)
    sem_norm = _normalize_scores(sem_hits)

    merged: Dict[int, Dict] = {}
    for rank, hit in enumerate(bm25_hits, start=1):
        cid = hit["chunk_id"]
        merged[cid] = {
            **hit,
            "bm25_score": hit["score"],
            "semantic_score": 0.0,
            "_rrf": 1.0 / (60 + rank),
        }

    for rank, hit in enumerate(sem_hits, start=1):
        cid = hit["chunk_id"]
        if cid not in merged:
            merged[cid] = {
                **hit,
                "bm25_score": 0.0,
                "semantic_score": hit["score"],
                "_rrf": 1.0 / (60 + rank),
            }
        else:
            merged[cid]["semantic_score"] = hit["score"]
            merged[cid]["_rrf"] += 1.0 / (60 + rank)

    results: List[Dict] = []
    for cid, item in merged.items():
        b_s = bm25_norm.get(cid, 0.0)
        s_s = sem_norm.get(cid, 0.0)
        combined = (1.0 - alpha) * b_s + alpha * s_s + 0.1 * item.pop("_rrf")
        item["score"] = round(combined, 6)
        results.append(item)

    results.sort(key=lambda x: x["score"], reverse=True)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    try:
        from ..analytics.metrics import record_retrieval_latency

        record_retrieval_latency(elapsed_ms)
    except Exception:
        pass
    return results[:top_k]
