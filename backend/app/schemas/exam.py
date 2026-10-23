import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class AnswerDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    answer_text: str
    is_correct: Optional[bool] = None
    option_order: Optional[int] = None
    explanation: Optional[str] = None
    rubric_json: Optional[Any] = None


class SourceDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: uuid.UUID
    evidence_start: int
    evidence_end: int
    evidence_quote: str
    retrieval_score: Optional[float] = None


class QuestionDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_type: str
    ability_level: str
    bloom_level: str
    stem: str
    order_index: int
    answers: List[AnswerDetailResponse] = Field(default_factory=list)
    sources: List[SourceDetailResponse] = Field(default_factory=list)


class ExamSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    total_questions: int
    ability_distribution: Dict[str, Any]
    review_status: str
    created_at: datetime
    updated_at: datetime


class ExamDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    document_id: uuid.UUID
    job_id: Optional[uuid.UUID] = None
    total_questions: int
    ability_distribution: Dict[str, Any]
    review_status: str
    created_at: datetime
    updated_at: datetime
    questions: List[QuestionDetailResponse] = Field(default_factory=list)


class UpdateQuestionItem(BaseModel):
    id: uuid.UUID
    stem: Optional[str] = None
    ability_level: Optional[str] = None
    bloom_level: Optional[str] = None


class UpdateExamRequest(BaseModel):
    expected_updated_at: datetime
    title: Optional[str] = None
    questions: Optional[List[UpdateQuestionItem]] = None


class ReviewExamRequest(BaseModel):
    expected_updated_at: datetime
