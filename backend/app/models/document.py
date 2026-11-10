import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, BigInteger, Text, DateTime, ForeignKey, CheckConstraint, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    file_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    content_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    page_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="PROCESSING",
    )
    extraction_error: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    indexed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    __table_args__ = (
        CheckConstraint("file_type IN ('pdf', 'docx', 'txt')", name="check_doc_file_type"),
        CheckConstraint("file_size_bytes > 0 AND file_size_bytes <= 20971520", name="check_doc_file_size"),
        CheckConstraint("page_count >= 0", name="check_doc_page_count"),
        CheckConstraint(
            "status IN ('PROCESSING', 'READY', 'EXTRACTION_FAILED', 'ERROR')",
            name="check_doc_status",
        ),
        Index(
            "uq_documents_owner_content_not_deleted",
            "owner_id",
            "content_sha256",
            unique=True,
            postgresql_where=deleted_at.is_(None),
        ),
    )

    # Relationships
    owner = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="document")
    jobs = relationship("GenerationJob", back_populates="document")
    job_links = relationship("JobDocument", back_populates="document", passive_deletes="all")
    exam_links = relationship("ExamDocument", back_populates="document", passive_deletes="all")
