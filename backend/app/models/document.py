"""SQLAlchemy model for documents."""

from sqlalchemy import Column, Integer, String, DateTime, Text, func
from sqlalchemy.orm import relationship

from ..db import Base


class Document(Base):
    """Represents an uploaded document and its processing lifecycle metadata."""

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    filename = Column(String, nullable=False, unique=True)
    checksum = Column(String, nullable=False, index=True)
    owner_id = Column(Integer, nullable=False)
    organization_id = Column(Integer, nullable=False)
    language = Column(String, nullable=True)
    doc_type = Column(String, nullable=True, default="general")
    version = Column(Integer, nullable=False, default=1)
    page_count = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="uploaded")
    error_message = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    pages = relationship(
        "DocumentPage",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )
