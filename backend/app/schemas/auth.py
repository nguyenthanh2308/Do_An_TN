import uuid
from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    must_change_password: bool


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=12, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_utf8_length(cls, v: str) -> str:
        encoded = v.encode("utf-8")
        if len(encoded) < 12 or len(encoded) > 72:
            raise ValueError("Mật khẩu mới phải từ 12 đến 72 byte UTF-8.")
        return v
