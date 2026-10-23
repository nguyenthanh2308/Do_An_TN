from pydantic import BaseModel, Field
from typing import Generic, TypeVar, List, Optional, Dict, Any

T = TypeVar("T")


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str
    details: Dict[str, Any] = Field(default_factory=dict)


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    page: int
    page_size: int
    total: int
