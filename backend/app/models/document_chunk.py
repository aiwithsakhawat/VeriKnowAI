"""SQLAlchemy model for document chunks used in retrieval and indexing."""

from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, func
from sqlalchemy.orm import relationship

from ..db import Base


class DocumentChunk(Base):
    """Represents a text chunk derived from a document page for search and RAG."""

    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    text_content = Column(Text, nullable=False)
    strategy = Column(String, nullable=False, default="recursive")
    language = Column(String, nullable=True)
    token_count = Column(Integer, nullable=False, default=0)
    embedding_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("Document", back_populates="chunks")
