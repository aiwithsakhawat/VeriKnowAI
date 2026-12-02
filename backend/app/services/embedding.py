"""Embedding generation and Qdrant vector store integration."""

import hashlib
import json
import math
import re
from typing import List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models.document import Document
from ..models.document_chunk import DocumentChunk

_embedder: Optional[object] = None
_qdrant_client: Optional[QdrantClient] = None
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")


def _local_hash_embedding(text: str, dim: int) -> List[float]:
    """Deterministic feature-hashing embedding for offline/test environments."""
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return vec

    features = list(tokens)
    for token in tokens:
        if len(token) >= 3:
            features.extend(token[i : i + 3] for i in range(len(token) - 2))

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 1) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _get_sentence_transformer():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _embedder


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Generate normalized vector embeddings for a batch of texts."""
    if not texts:
        return []

    if settings.USE_LOCAL_HASH_EMBEDDINGS or settings.TESTING:
        return [_local_hash_embedding(t, settings.EMBEDDING_DIM) for t in texts]

    try:
        model = _get_sentence_transformer()
        vectors = model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]
    except Exception:
        return [_local_hash_embedding(t, settings.EMBEDDING_DIM) for t in texts]


def get_qdrant_client() -> QdrantClient:
    """Return a shared QdrantClient (in-memory during tests, remote otherwise)."""
    global _qdrant_client
    if _qdrant_client is None:
        if settings.USE_IN_MEMORY_QDRANT or settings.TESTING:
            _qdrant_client = QdrantClient(":memory:")
        else:
            _qdrant_client = QdrantClient(url=settings.QDRANT_URL, timeout=10.0)
    return _qdrant_client


def ensure_collection(vector_size: int) -> None:
    """Ensure the Qdrant vector collection exists with the expected dimension."""
    client = get_qdrant_client()
    existing = [c.name for c in client.get_collections().collections]
    if settings.QDRANT_COLLECTION not in existing:
        client.create_collection(
            collection_name=settings.QDRANT_COLLECTION,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )


def upsert_chunk_embeddings(document_id: int, db: Session) -> int:
    """Embed all chunks for a document and upsert vectors + payloads to Qdrant."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document with id {document_id} not found")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    if not chunks:
        raise ValueError(f"No chunks found for document {document_id}")

    vectors = embed_texts([c.text_content for c in chunks])
    dim = len(vectors[0]) if vectors else settings.EMBEDDING_DIM

    points: List[PointStruct] = []
    for chunk, vec in zip(chunks, vectors):
        chunk.embedding_json = json.dumps(vec)
        points.append(
            PointStruct(
                id=chunk.id,
                vector=vec,
                payload={
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "page_number": chunk.page_number,
                    "chunk_index": chunk.chunk_index,
                    "language": chunk.language,
                    "text": chunk.text_content,
                },
            )
        )

    try:
        ensure_collection(dim)
        get_qdrant_client().upsert(collection_name=settings.QDRANT_COLLECTION, points=points)
    except Exception:
        # DB embedding_json remains persisted so cosine fallback still works
        pass

    doc.status = "indexed"
    db.commit()
    return len(points)


def delete_document_vectors(document_id: int) -> None:
    """Remove all vectors belonging to `document_id` from Qdrant."""
    client = get_qdrant_client()
    existing = [c.name for c in client.get_collections().collections]
    if settings.QDRANT_COLLECTION not in existing:
        return
    client.delete(
        collection_name=settings.QDRANT_COLLECTION,
        points_selector=FilterSelector(
            filter=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            )
        ),
    )
