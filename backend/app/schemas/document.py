"""Pydantic schemas for document endpoints."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class DocumentCreateResponse(BaseModel):
    id: int
    filename: str
    checksum: str
    status: str = "uploaded"

    model_config = ConfigDict(from_attributes=True)


class DocumentDetailResponse(BaseModel):
    id: int
    title: str
    filename: str
    checksum: str
    language: Optional[str] = None
    doc_type: Optional[str] = None
    version: int = 1
    page_count: int = 0
    status: str
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
