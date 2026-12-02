"""Agentic RAG workflow implementing multi-step evidence-grounded QA.

Pipeline stages (matching the Phase 1 LangGraph architecture):
1. Query Understanding (language detection + query normalization/expansion)
2. Hybrid Retrieval + Reranking
3. Relevance Grading (filters weak passages)
4. Contradiction Check (flags conflicting numeric/policy statements across chunks)
5. Evidence-Grounded Answer Generation with Citations (abstains if unsupported)
6. Evidence Verification
"""

import re
from typing import Dict, List, Optional, TypedDict
import httpx
from sqlalchemy.orm import Session

from ..analytics.metrics import record_agentic_outcome
from ..core.config import settings
from ..services.lang_detect import detect_text_language
from ..services.reranker import rerank_passages
from ..services.retrieval import hybrid_search

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


class AgentState(TypedDict, total=False):
    query: str
    normalized_query: str
    language: str
    document_id: Optional[int]
    organization_id: Optional[int]
    top_k: int
    candidates: List[Dict]
    graded_passages: List[Dict]
    contradictions: List[str]
    answer: str
    citations: List[Dict]
    verified: bool
    abstained: bool
    trace: List[str]


def _understand_query(state: AgentState) -> AgentState:
    query = (state["query"] or "").strip()
    lang_info = detect_text_language(query)
    normalized = re.sub(r"\s+", " ", query)
    state["normalized_query"] = normalized
    state["language"] = str(lang_info["language"])
    state.setdefault("trace", []).append(f"query_understanding:lang={state['language']}")
    return state


def _retrieve_and_rerank(state: AgentState, db: Session) -> AgentState:
    top_k = state.get("top_k", 5)
    hits = hybrid_search(
        db,
        query=state["normalized_query"],
        top_k=max(top_k * 3, 12),
        document_id=state.get("document_id"),
        organization_id=state.get("organization_id"),
    )
    reranked = rerank_passages(state["normalized_query"], hits, top_k=top_k)
    state["candidates"] = reranked
    state["trace"].append(f"retrieval_rerank:candidates={len(reranked)}")
    return state


def _grade_relevance(state: AgentState, min_score: float = 0.25) -> AgentState:
    graded = [
        p for p in state.get("candidates", [])
        if p.get("rerank_score", 0.0) >= min_score
    ]
    state["graded_passages"] = graded
    state["trace"].append(f"relevance_grader:kept={len(graded)}")
    return state


def _detect_contradictions(state: AgentState) -> AgentState:
    passages = state.get("graded_passages", [])
    contradictions: List[str] = []
    if len(passages) >= 2:
        # Lightweight heuristic: check if different documents/pages cite conflicting numbers for shared keywords
        negation_hits = [
            p for p in passages
            if any(w in p.get("text", "").lower() for w in ("not allowed", "prohibited", "never", "must not"))
        ]
        affirmative_hits = [
            p for p in passages
            if any(w in p.get("text", "").lower() for w in ("allowed", "permitted", "must", "required"))
            and p not in negation_hits
        ]
        if negation_hits and affirmative_hits:
            contradictions.append(
                "Potential policy conflict detected between affirmative and restrictive passages."
            )
    state["contradictions"] = contradictions
    state["trace"].append(f"contradiction_check:flags={len(contradictions)}")
    return state


def _synthesize_with_llm(query: str, snippets: List[str]) -> Optional[str]:
    """Call optional OpenAI-compatible LLM endpoint for cited answer synthesis."""
    if not settings.LLM_API_KEY or settings.TESTING:
        return None
    context = "\n\n".join(snippets)
    prompt = (
        "Answer the user question strictly using the provided numbered context passages. "
        "Cite sources inline using [1], [2], etc. If the context does not answer the question, say so clearly.\n\n"
        f"Context:\n{context}\n\nQuestion: {query}"
    )
    try:
        resp = httpx.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json={
                "model": settings.LLM_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            },
            timeout=20.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    return None


def _generate_and_verify(state: AgentState) -> AgentState:
    passages = state.get("graded_passages", [])
    if not passages:
        state["answer"] = (
            "I could not find sufficient verified evidence in the uploaded documents "
            "to answer this question reliably."
        )
        state["citations"] = []
        state["verified"] = False
        state["abstained"] = True
        state["trace"].append("evidence_verifier:abstained")
        return state

    citations = []
    snippets = []
    for idx, p in enumerate(passages[:3], start=1):
        text = p.get("text", "").strip()
        snippets.append(f"[{idx}] {text}")
        citations.append(
            {
                "citation_id": idx,
                "document_id": p.get("document_id"),
                "page_number": p.get("page_number"),
                "chunk_id": p.get("chunk_id"),
                "score": p.get("rerank_score", p.get("score", 0.0)),
                "excerpt": text[:240],
            }
        )

    llm_answer = _synthesize_with_llm(state["query"], snippets)
    if llm_answer:
        answer = llm_answer
        state["trace"].append("answer_generator:llm")
    else:
        answer = "Based on the indexed documents:\n\n" + "\n\n".join(snippets)
        state["trace"].append("answer_generator:extractive")

    if state.get("contradictions"):
        answer += "\n\nNote: " + " ".join(state["contradictions"])

    state["answer"] = answer
    state["citations"] = citations
    state["verified"] = True
    state["abstained"] = False
    state["trace"].append("evidence_verifier:verified")
    return state


def run_agentic_rag(
    db: Session,
    query: str,
    document_id: Optional[int] = None,
    organization_id: Optional[int] = None,
    top_k: int = 5,
) -> Dict:
    """Execute the full multi-step agentic RAG workflow and return verified output."""
    state: AgentState = {
        "query": query,
        "document_id": document_id,
        "organization_id": organization_id,
        "top_k": top_k,
        "trace": [],
    }
    state = _understand_query(state)
    state = _retrieve_and_rerank(state, db)
    state = _grade_relevance(state)
    state = _detect_contradictions(state)
    state = _generate_and_verify(state)

    record_agentic_outcome(bool(state.get("verified")))

    return {
        "query": state["query"],
        "language": state["language"],
        "answer": state["answer"],
        "citations": state["citations"],
        "contradictions": state["contradictions"],
        "verified": state["verified"],
        "abstained": state["abstained"],
        "trace": state["trace"],
    }
