"""Prometheus metrics and JSON analytics summary for VeriKnow AI."""

from typing import Dict, List
from fastapi import APIRouter, Depends, Response
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models.document import Document
from ..models.document_chunk import DocumentChunk
from ..models.document_page import DocumentPage

router = APIRouter(tags=["analytics"])

REGISTRY = CollectorRegistry()

REQUEST_COUNTER = Counter(
    "veriknow_agentic_requests_total",
    "Total agentic RAG questions processed",
    ["outcome"],
    registry=REGISTRY,
)

RETRIEVAL_LATENCY_MS = Histogram(
    "veriknow_retrieval_latency_ms",
    "Hybrid retrieval latency in milliseconds",
    buckets=(5, 10, 25, 50, 100, 250, 500, 1000, 2500),
    registry=REGISTRY,
)

DOCUMENTS_GAUGE = Gauge(
    "veriknow_documents_total",
    "Number of documents in the system by status",
    ["status"],
    registry=REGISTRY,
)

CHUNKS_GAUGE = Gauge(
    "veriknow_chunks_total",
    "Total number of indexed document chunks",
    registry=REGISTRY,
)

_recent_latencies: List[float] = []
_outcome_counts: Dict[str, int] = {"verified": 0, "abstained": 0}


def record_retrieval_latency(ms: float) -> None:
    """Record retrieval duration in Prometheus histogram and rolling buffer."""
    RETRIEVAL_LATENCY_MS.observe(ms)
    _recent_latencies.append(round(ms, 2))
    if len(_recent_latencies) > 100:
        del _recent_latencies[0]


def record_agentic_outcome(verified: bool) -> None:
    """Record whether an agentic answer passed evidence verification."""
    label = "verified" if verified else "abstained"
    REQUEST_COUNTER.labels(outcome=label).inc()
    _outcome_counts[label] = _outcome_counts.get(label, 0) + 1


def _refresh_db_gauges(db: Session) -> Dict[str, int]:
    status_rows = (
        db.query(Document.status, func.count(Document.id))
        .group_by(Document.status)
        .all()
    )
    counts = {status: int(cnt) for status, cnt in status_rows}
    for status_name, cnt in counts.items():
        DOCUMENTS_GAUGE.labels(status=status_name).set(cnt)

    total_chunks = db.query(func.count(DocumentChunk.id)).scalar() or 0
    CHUNKS_GAUGE.set(int(total_chunks))
    return counts


@router.get("/metrics")
async def prometheus_metrics(db: Session = Depends(get_db)):
    """Expose Prometheus metrics scrape endpoint."""
    _refresh_db_gauges(db)
    payload = generate_latest(REGISTRY)
    return Response(content=payload, media_type="text/plain; version=0.0.4")


@router.get("/api/analytics/summary")
async def analytics_summary(db: Session = Depends(get_db)):
    """Return structured analytics JSON consumed by the React Analytics dashboard."""
    status_counts = _refresh_db_gauges(db)
    total_docs = sum(status_counts.values())
    total_pages = int(db.query(func.count(DocumentPage.id)).scalar() or 0)
    total_chunks = int(db.query(func.count(DocumentChunk.id)).scalar() or 0)

    avg_latency = (
        round(sum(_recent_latencies) / len(_recent_latencies), 2)
        if _recent_latencies
        else 0.0
    )
    sorted_lat = sorted(_recent_latencies)
    p95_idx = int(0.95 * (len(sorted_lat) - 1)) if sorted_lat else 0
    p95_latency = sorted_lat[p95_idx] if sorted_lat else 0.0

    return {
        "documents": {
            "total": total_docs,
            "by_status": status_counts,
        },
        "pages_total": total_pages,
        "chunks_total": total_chunks,
        "retrieval": {
            "avg_latency_ms": avg_latency,
            "p95_latency_ms": p95_latency,
            "recent_latencies_ms": list(_recent_latencies[-20:]),
        },
        "agentic": dict(_outcome_counts),
    }
