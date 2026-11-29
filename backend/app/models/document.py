from sqlalchemy import Column, String, UUID, ForeignKey, DateTime, Boolean, Integer, Text, JSON
from sqlalchemy.orm import relationship
import uuid
from datetime import datetime

from ..database import Base
from ..core.time import utcnow_naive


class Document(Base):
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    checksum_sha256 = Column(String(64), nullable=True)
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime, default=utcnow_naive)
    updated_at = Column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)
    
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False, index=True)
    content = Column(Text, nullable=False)
    embedding_id = Column(String(255), nullable=False, index=True)
    embedding_provider_id = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime, default=utcnow_naive)
    
    document = relationship("Document", back_populates="chunks")
    embedding_row = relationship(
        "DocumentChunkEmbedding",
        uselist=False,
        cascade="all, delete-orphan",
        primaryjoin="DocumentChunk.id == DocumentChunkEmbedding.chunk_id",
        foreign_keys="DocumentChunkEmbedding.chunk_id",
    )


class DocumentChunkEmbedding(Base):
    """Persisted embedding vector for one chunk (computed at ingest, not per query)."""

    __tablename__ = "document_chunk_embeddings"

    chunk_id = Column(
        UUID(as_uuid=True),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    model = Column(String(128), nullable=True)
    dimensions = Column(Integer, nullable=True)
    vector = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow_naive)
