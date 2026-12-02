# VeriKnow AI – Retrieval Evaluation Report

## Run Configuration
- **Command**: `python -m backend.app.evaluation.retrieval_eval --bench datasets/evaluation/benchmark.jsonl --top_k 5 --demo`
- **Retrieval Mode**: Hybrid (`bm25_search` + `semantic_search` with Reciprocal Rank Fusion)
- **Corpus**: `datasets/evaluation/sample_corpus.jsonl` (5 chunks across English and Urdu)
- **Benchmark**: `datasets/evaluation/benchmark.jsonl` (5 queries, 1 relevant chunk ID per query)
- **Embedding Backend**: Local deterministic hash embeddings (`USE_LOCAL_HASH_EMBEDDINGS=true`, dim=384) with Qdrant `:memory:`

## Observed Metrics (`top_k = 5`)

| Metric | Value | Notes |
|---|---|---|
| Queries Evaluated | 5 | Multilingual (4 English, 1 Urdu) |
| Recall@5 | 1.0000 | All relevant chunks retrieved in top 5 |
| Precision@5 | 0.2000 | 1 ground-truth relevant chunk per query out of 5 returned slots (`1/5 = 0.20`) |
| MRR | 1.0000 | Every ground-truth chunk ranked at position 1 |
| NDCG@5 | 1.0000 | Optimal ranking order across all benchmark queries |

## Scope & Next Steps
- These results validate the end-to-end hybrid retrieval and evaluation pipeline in isolated demo mode.
- For production benchmarking, disable `USE_LOCAL_HASH_EMBEDDINGS`, point Qdrant and PostgreSQL to populated instances, and evaluate against a larger domain corpus (`~250+` Q&A pairs as outlined in Phase 1).
