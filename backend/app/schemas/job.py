import uuid
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict


def generation_document_ids(config: Dict[str, Any]) -> List[uuid.UUID]:
    values = config.get("document_ids") or [config["document_id"]]
    return sorted({uuid.UUID(str(value)) for value in values}, key=str)


def canonical_generation_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize source sets while keeping the legacy primary field in storage."""
    ids = generation_document_ids(config)
    result = {key: value for key, value in config.items() if key not in {"document_id", "document_ids"}}
    result.setdefault("generation_mode", "STANDARD")
    if result["generation_mode"] == "FAST":
        result["ability_distribution"] = {"trung_binh": 50, "kha": 30, "gioi": 20}
    result.setdefault("exam_profile", "BALANCED")
    result.setdefault("language", "vi")
    return {**result, "document_id": str(ids[0]), "document_ids": [str(value) for value in ids]}


class CreateGenerationJobRequest(BaseModel):
    document_id: Optional[uuid.UUID] = None
    document_ids: Optional[List[uuid.UUID]] = Field(default=None, min_length=1, max_length=20)
    question_count: int = Field(..., ge=1, le=50)
    ability_distribution: Dict[str, int]
    question_types: List[str]
    exam_profile: str = Field(default="BALANCED")
    language: str = Field(default="vi")
    generation_mode: str = Field(default="STANDARD", pattern="^(STANDARD|FAST)$")

    @model_validator(mode="after")
    def apply_generation_mode(self):
        if self.generation_mode == "FAST":
            self.ability_distribution = {"trung_binh": 50, "kha": 30, "gioi": 20}
        return self

    @model_validator(mode="after")
    def validate_documents(self):
        if (self.document_id is None) == (self.document_ids is None):
            raise ValueError("Chỉ cung cấp một trong document_id hoặc document_ids.")
        if self.document_ids is not None:
            if len(set(self.document_ids)) != len(self.document_ids):
                raise ValueError("document_ids không được chứa tài liệu trùng lặp.")
            self.document_ids = sorted(self.document_ids, key=str)
        return self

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
    document_ids: List[uuid.UUID] = Field(default_factory=list)


class CreateJobSuccessResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    requested_count: int
    request_id: str
