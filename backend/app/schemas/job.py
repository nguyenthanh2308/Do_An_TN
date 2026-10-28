import uuid
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator, ConfigDict


class CreateGenerationJobRequest(BaseModel):
    document_id: uuid.UUID
    question_count: int = Field(..., ge=1, le=50)
    ability_distribution: Dict[str, int]
    question_types: List[str]
    exam_profile: str = Field(default="BALANCED")
    language: str = Field(default="vi")

    @field_validator("exam_profile")
    @classmethod
    def validate_exam_profile(cls, v: str) -> str:
        if v not in {"BALANCED", "THEORY"}:
            raise ValueError("exam_profile chỉ chấp nhận BALANCED hoặc THEORY.")
        return v

    @field_validator("ability_distribution")
    @classmethod
    def validate_ability_dist(cls, v: Dict[str, int]) -> Dict[str, int]:
        total = sum(v.get(lvl, 0) for lvl in ["trung_binh", "kha", "gioi"])
        if total != 100:
            raise ValueError(f"Tổng 3 mức năng lực trung_binh/kha/gioi phải bằng 100% (hiện tại: {total}%).")
        return v

    @field_validator("question_types")
    @classmethod
    def validate_types(cls, v: List[str]) -> List[str]:
        allowed = {"MCQ", "TRUE_FALSE", "ESSAY"}
        if not v:
            raise ValueError("question_types không được rỗng.")
        for item in v:
            if item not in allowed:
                raise ValueError(f"Dạng câu hỏi '{item}' không hợp lệ. Chỉ chấp nhận: {allowed}")
        return list(dict.fromkeys(v))


class GenerationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: uuid.UUID
    status: str
    requested_count: int
    valid_count: int
    failed_count: int
    progress_percent: int
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    exam_id: Optional[uuid.UUID] = None
    next_retry_at: Optional[datetime] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class CreateJobSuccessResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    requested_count: int
    request_id: str
