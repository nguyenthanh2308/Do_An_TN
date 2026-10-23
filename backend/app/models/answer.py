import uuid
from typing import Optional, Dict, Any
from sqlalchemy import String, Integer, Boolean, Text, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class Answer(Base):
    __tablename__ = "answers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    answer_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    is_correct: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
    )
    option_order: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )
    explanation: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    rubric_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("option_order IS NULL OR option_order >= 1", name="check_answer_option_order"),
        Index(
            "uq_answers_question_option_order_not_null",
            "question_id",
            "option_order",
            unique=True,
            postgresql_where=option_order.is_not(None),
        ),
    )

    # Relationships
    question = relationship("Question", back_populates="answers")
