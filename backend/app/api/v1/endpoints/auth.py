from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import verify_password, hash_password, create_access_token
from app.core.errors import AppException
from app.core.rate_limiter import limiter
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, ChangePasswordRequest
from app.api.deps import get_current_user

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def login(
    request: Request,
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        raise AppException(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Email hoặc mật khẩu không chính xác.",
        )

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "credential_version": user.credential_version,
        "must_change_password": user.must_change_password,
    }
    access_token = create_access_token(token_data)

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        must_change_password=user.must_change_password,
    )


@router.post("/change-password")
async def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise AppException(
            status_code=401,
            code="INVALID_CURRENT_PASSWORD",
            message="Mật khẩu hiện tại không chính xác.",
        )

    new_hash = hash_password(payload.new_password)
    current_user.password_hash = new_hash
    current_user.credential_version += 1
    current_user.must_change_password = False

    await db.commit()

    return {
        "message": "Đổi mật khẩu thành công. Vui lòng đăng nhập lại bằng mật khẩu mới.",
    }
