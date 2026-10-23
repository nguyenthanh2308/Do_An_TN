import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Boolean, Text, DateTime, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    token_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    token_count_is_estimate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    page_start: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )
    page_end: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )
    char_start: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    char_end: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    content_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    vector_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )
    embedding_model: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    embedding_dimension: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=768,
    )
    indexed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("token_count > 0", name="check_chunk_token_count"),
        CheckConstraint("char_start >= 0", name="check_chunk_char_start"),
        CheckConstraint("char_end > char_start", name="check_chunk_char_end"),
        CheckConstraint("embedding_dimension = 768", name="check_chunk_dimension"),
        UniqueConstraint("document_id", "chunk_index", name="uq_chunks_document_index"),
    )

    # Relationships
    document = relationship("Document", back_populates="chunks")
    question_sources = relationship("QuestionSource", back_populates="chunk")
