"""Retrieval evaluation utilities.

Computes classic IR metrics: Recall@K, Precision@K, MRR, and NDCG@K.

Usage (database mode):
$ python -m backend.app.evaluation.retrieval_eval --bench datasets/evaluation/benchmark.jsonl --top_k 10

Usage (self-contained in-memory demo mode):
$ python -m backend.app.evaluation.retrieval_eval --bench datasets/evaluation/benchmark.jsonl --top_k 5 --demo
"""

import argparse
import json
import os
from pathlib import Path
from typing import Dict, List

import numpy as np
from tqdm import tqdm


def load_jsonl(path: Path) -> List[Dict]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def compute_metrics(results: List[int], relevant: List[int], top_k: int) -> Dict[str, float]:
    """Compute Recall@K, Precision@K, MRR, and NDCG@K for a single query."""
    results_k = results[:top_k]
    rel_set = set(relevant)
    retrieved_set = set(results_k)

    recall = len(retrieved_set & rel_set) / len(rel_set) if rel_set else 0.0
    precision = len(retrieved_set & rel_set) / max(top_k, 1)

    mrr = 0.0
    for rank, cid in enumerate(results_k, start=1):
        if cid in rel_set:
            mrr = 1.0 / rank
            break

    dcg = 0.0
    for i, cid in enumerate(results_k):
        if cid in rel_set:
            dcg += 1.0 / np.log2(i + 2)
    ideal_dcg = sum(1.0 / np.log2(i + 2) for i in range(min(len(rel_set), top_k)))
    ndcg = float(dcg / ideal_dcg) if ideal_dcg > 0 else 0.0

    return {
        "recall": float(recall),
        "precision": float(precision),
        "mrr": float(mrr),
        "ndcg": float(ndcg),
    }


def _seed_demo_corpus(db, corpus_path: Path) -> None:
    from ..models.document import Document
    from ..models.document_chunk import DocumentChunk
    from ..services.embedding import upsert_chunk_embeddings

    entries = load_jsonl(corpus_path)
    doc_ids = sorted({int(e["document_id"]) for e in entries})
    for did in doc_ids:
        db.add(
            Document(
                id=did,
                title=f"Demo Doc {did}",
                filename=f"demo_{did}.pdf",
                checksum=f"demo-checksum-{did}",
                owner_id=1,
                organization_id=1,
                status="chunked",
            )
        )
    db.flush()

    for idx, entry in enumerate(entries):
        db.add(
            DocumentChunk(
                id=int(entry["chunk_id"]),
                document_id=int(entry["document_id"]),
                page_number=int(entry.get("page_number", 1)),
                chunk_index=idx,
                text_content=entry["text"],
                strategy="demo",
                language=entry.get("language", "en"),
                token_count=len(entry["text"].split()),
            )
        )
    db.commit()

    for did in doc_ids:
        upsert_chunk_embeddings(did, db)


def evaluate(
    benchmark_path: Path,
    top_k: int = 10,
    demo: bool = False,
    corpus_path: Path = Path("datasets/evaluation/sample_corpus.jsonl"),
) -> Dict:
    """Evaluate hybrid_search on a JSONL benchmark and return mean IR metrics."""
    if demo:
        os.environ["TESTING"] = "true"
        os.environ["USE_IN_MEMORY_QDRANT"] = "true"
        os.environ["USE_LOCAL_HASH_EMBEDDINGS"] = "true"

    from ..db import Base, SessionLocal, engine
    from ..models import document, document_chunk, document_page  # noqa: F401
    from ..services.retrieval import hybrid_search

    Base.metadata.create_all(bind=engine)
    bench = load_jsonl(benchmark_path)
    agg = {"recall": [], "precision": [], "mrr": [], "ndcg": []}

    db = SessionLocal()
    try:
        if demo:
            _seed_demo_corpus(db, corpus_path)

        for entry in tqdm(bench, desc="Evaluating queries"):
            query = entry["query"]
            relevant = entry.get("relevant_chunk_ids", [])
            hits = hybrid_search(db, query, top_k=top_k * 2)
            retrieved_ids = [h["chunk_id"] for h in hits]
            metrics = compute_metrics(retrieved_ids, relevant, top_k)
            for k, v in metrics.items():
                agg[k].append(v)
    finally:
        db.close()

    return {
        "queries_evaluated": len(bench),
        "top_k": top_k,
        "metrics": {k: round(float(np.mean(v)) if v else 0.0, 4) for k, v in agg.items()},
    }


def main():
    parser = argparse.ArgumentParser(description="Run retrieval evaluation on a benchmark.")
    parser.add_argument("--bench", type=Path, required=True, help="Path to benchmark JSONL file")
    parser.add_argument("--top_k", type=int, default=10, help="Cut-off rank for metrics")
    parser.add_argument("--demo", action="store_true", help="Seed an isolated in-memory corpus")
    parser.add_argument(
        "--corpus",
        type=Path,
        default=Path("datasets/evaluation/sample_corpus.jsonl"),
        help="Path to demo corpus JSONL",
    )
    args = parser.parse_args()

    result = evaluate(args.bench, top_k=args.top_k, demo=args.demo, corpus_path=args.corpus)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
