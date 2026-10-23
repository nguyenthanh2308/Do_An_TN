import uuid
from datetime import datetime
from sqlalchemy import String, Integer, Text, DateTime, ForeignKey, CheckConstraint, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    exam_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exams.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    ability_level: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    bloom_level: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    stem: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "question_type IN ('MCQ', 'TRUE_FALSE', 'FILL_BLANK', 'ESSAY')",
            name="check_question_type",
        ),
        CheckConstraint(
            "ability_level IN ('trung_binh', 'kha', 'gioi')",
            name="check_question_ability_level",
        ),
        CheckConstraint(
            "bloom_level IN ('Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create')",
            name="check_question_bloom_level",
        ),
        CheckConstraint("order_index >= 1", name="check_question_order_index"),
        UniqueConstraint("exam_id", "order_index", name="uq_questions_exam_order"),
    )

    # Relationships
    exam = relationship("Exam", back_populates="questions")
    answers = relationship("Answer", back_populates="question", cascade="all, delete-orphan", order_by="Answer.option_order")
    sources = relationship("QuestionSource", back_populates="question", cascade="all, delete-orphan")
