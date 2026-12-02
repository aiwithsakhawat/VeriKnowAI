"""Shared pytest fixtures for VeriKnow AI backend tests."""

import os
import shutil
from pathlib import Path

os.environ["TESTING"] = "true"
os.environ["USE_IN_MEMORY_QDRANT"] = "true"
os.environ["USE_LOCAL_HASH_EMBEDDINGS"] = "true"

import pytest
from fastapi.testclient import TestClient

from ..core.config import settings
from ..db import Base, engine
from ..main import app
from ..services import embedding as embedding_service


@pytest.fixture(autouse=True)
def clean_test_environment(tmp_path):
    """Reset SQLite tables, Qdrant in-memory state, and upload directory per test."""
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    settings.UPLOAD_DIR = str(upload_dir)

    # Reset DB schema
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    # Reset in-memory Qdrant client
    embedding_service._qdrant_client = None

    yield

    if upload_dir.exists():
        shutil.rmtree(upload_dir, ignore_errors=True)


@pytest.fixture
def client():
    """Provide a FastAPI TestClient wired to the isolated test environment."""
    return TestClient(app)
