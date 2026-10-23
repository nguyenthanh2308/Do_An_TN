import uuid
from typing import Optional
from sqlalchemy import Integer, Text, Float, ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class QuestionSource(Base):
    __tablename__ = "question_sources"

    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_chunks.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )
    evidence_start: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )
    evidence_end: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )
    evidence_quote: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    retrieval_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("evidence_start >= 0", name="check_source_evidence_start"),
        CheckConstraint("evidence_end > evidence_start", name="check_source_evidence_end"),
    )

    # Relationships
    question = relationship("Question", back_populates="sources")
    chunk = relationship("DocumentChunk", back_populates="question_sources")
