"""FastAPI application entry point for VeriKnow AI."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .analytics.metrics import router as analytics_router
from .api.agentic import router as agentic_router
from .api.auth import router as auth_router
from .api.chunk import router as chunk_router
from .api.embed import router as embed_router
from .api.extract import router as extract_router
from .api.language import router as language_router
from .api.ocr import router as ocr_router
from .api.rerank import router as rerank_router
from .api.search import router as search_router
from .api.upload import router as upload_router
from .core.config import settings
from .db import Base, engine

# Ensure all ORM models are registered before creating tables
from .models import document, document_chunk, document_page, user  # noqa: F401


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


# Create tables eagerly in test/SQLite mode so TestClient without lifespan works cleanly
if settings.TESTING or settings.DATABASE_URL.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="VeriKnow AI Backend",
    description="Enterprise-grade, multilingual, evidence-grounded knowledge-intelligence platform.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(upload_router)
app.include_router(extract_router)
app.include_router(ocr_router)
app.include_router(language_router)
app.include_router(chunk_router)
app.include_router(embed_router)
app.include_router(search_router)
app.include_router(rerank_router)
app.include_router(agentic_router)
app.include_router(analytics_router)


@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (_FRONTEND_DIST / "index.html").exists():
    if (_FRONTEND_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    async def serve_frontend_root():
        return FileResponse(str(_FRONTEND_DIST / "index.html"))
