"""Selected source documents, including documents not cited by a final question."""
import uuid

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class JobDocument(Base):
    __tablename__ = "job_documents"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("generation_jobs.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT"), primary_key=True, index=True)

    job = relationship("GenerationJob", back_populates="document_links")
    document = relationship("Document", back_populates="job_links")


class ExamDocument(Base):
    __tablename__ = "exam_documents"

    exam_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT"), primary_key=True, index=True)

    exam = relationship("Exam", back_populates="document_links")
    document = relationship("Document", back_populates="exam_links")
