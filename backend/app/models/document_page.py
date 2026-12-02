"""SQLAlchemy model for document pages extracted from PDFs.

Each page retains its original page number and the extracted plain‑text.
Later stages (chunking, embeddings) will reference this table.
"""

from sqlalchemy import Column, Integer, String, Text, ForeignKey, Index
from sqlalchemy.orm import relationship
from ..db import Base

class DocumentPage(Base):
    __tablename__ = "document_pages"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    text_content = Column(Text, nullable=False)

    # Relationship back to Document (optional for ORM convenience)
    document = relationship("Document", back_populates="pages")

    __table_args__ = (
        Index("ix_doc_page_unique", "document_id", "page_number", unique=True),
    )
