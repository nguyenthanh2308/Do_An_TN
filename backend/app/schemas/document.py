import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class DocumentUploadResponse(BaseModel):
    document_id: uuid.UUID
    status: str
    title: str
    file_type: str
    file_size_bytes: int


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    file_type: str
    file_size_bytes: int
    content_sha256: str
    page_count: int
    status: str
    extraction_error: Optional[str]
    uploaded_at: datetime
    indexed_at: Optional[datetime]


class DocumentChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    token_count: int
    token_count_is_estimate: bool
    page_start: Optional[int]
    page_end: Optional[int]
    char_start: int
    char_end: int
    vector_id: str
    embedding_model: str
    embedding_dimension: int
    indexed_at: Optional[datetime]
