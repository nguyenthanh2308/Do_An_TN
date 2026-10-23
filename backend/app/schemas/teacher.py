import uuid
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict


class CreateTeacherRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    temporary_password: str = Field(..., min_length=12, max_length=72)

    @field_validator("temporary_password")
    @classmethod
    def validate_password_bytes(cls, v: str) -> str:
        encoded = v.encode("utf-8")
        if len(encoded) < 12 or len(encoded) > 72:
            raise ValueError("Mật khẩu tạm thời phải từ 12 đến 72 byte UTF-8.")
        return v


class ResetPasswordRequest(BaseModel):
    temporary_password: str = Field(..., min_length=12, max_length=72)

    @field_validator("temporary_password")
    @classmethod
    def validate_password_bytes(cls, v: str) -> str:
        encoded = v.encode("utf-8")
        if len(encoded) < 12 or len(encoded) > 72:
            raise ValueError("Mật khẩu tạm thời phải từ 12 đến 72 byte UTF-8.")
        return v


class TeacherResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    must_change_password: bool
    created_at: datetime
