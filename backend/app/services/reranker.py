"""Cross-encoder reranking service with lightweight lexical fallback."""

import re
from typing import Dict, List, Optional

from ..core.config import settings

_reranker_model: Optional[object] = None
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "in", "is", "it", "of", "on", "or", "that", "the", "this",
    "to", "was", "what", "when", "where", "which", "who", "why", "with",
}


def _get_cross_encoder():
    global _reranker_model
    if _reranker_model is None:
        from sentence_transformers import CrossEncoder

        _reranker_model = CrossEncoder(settings.RERANKER_MODEL)
    return _reranker_model


def _content_tokens(text: str) -> List[str]:
    tokens = _TOKEN_RE.findall((text or "").lower())
    filtered = [t for t in tokens if t not in _STOPWORDS and len(t) > 1]
    return filtered or tokens


def _lexical_rerank_score(
    query: str,
    text: str,
    bm25_score: float = 0.0,
    semantic_score: float = 0.0,
) -> float:
    q_tokens = _content_tokens(query)
    t_tokens = _content_tokens(text)
    if not q_tokens or not t_tokens:
        return 0.0

    q_set = set(q_tokens)
    t_set = set(t_tokens)
    # Exact or prefix stem match (e.g. exam vs examination)
    hits = 0
    for qt in q_set:
        if qt in t_set or any(tt.startswith(qt) or qt.startswith(tt) for tt in t_set if len(qt) >= 4 and len(tt) >= 4):
            hits += 1
    overlap = hits / len(q_set)

    exact_phrase_bonus = 0.2 if query.lower().strip() in (text or "").lower() else 0.0
    raw_sem = max(0.0, min(semantic_score, 1.0))
    bm25_bonus = 0.15 if bm25_score > 0 else 0.0
    score = 0.65 * overlap + 0.20 * raw_sem + bm25_bonus + exact_phrase_bonus
    return round(min(1.0, score), 6)


def rerank_passages(
    query: str,
    passages: List[Dict],
    top_k: int = 5,
) -> List[Dict]:
    """Rerank candidate passages for a query using BGE-Reranker or fallback scorer."""
    if not passages:
        return []

    scored_items: List[Dict] = []
    if not settings.USE_LOCAL_HASH_EMBEDDINGS and not settings.TESTING:
        try:
            model = _get_cross_encoder()
            pairs = [(query, p.get("text", "")) for p in passages]
            scores = model.predict(pairs)
            for p, s in zip(passages, scores):
                scored_items.append({**p, "rerank_score": round(float(s), 6)})
            scored_items.sort(key=lambda x: x["rerank_score"], reverse=True)
            return scored_items[:top_k]
        except Exception:
            pass

    for p in passages:
        score = _lexical_rerank_score(
            query,
            p.get("text", ""),
            bm25_score=float(p.get("bm25_score", 0.0)),
            semantic_score=float(p.get("semantic_score", p.get("score", 0.0))),
        )
        scored_items.append({**p, "rerank_score": score})

    scored_items.sort(key=lambda x: x["rerank_score"], reverse=True)
    return scored_items[:top_k]
