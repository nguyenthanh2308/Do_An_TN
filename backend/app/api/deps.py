import uuid
from typing import AsyncGenerator, Optional
from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.errors import AppException
from app.models.user import User


async def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AppException(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Yêu cầu tiêu đề Authorization chứa Bearer token hợp lệ.",
        )

    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
    except Exception as e:
        raise AppException(
            status_code=401,
            code="INVALID_TOKEN",
            message=str(e),
        )

    user_id_str = payload.get("sub")
    if not user_id_str:
        raise AppException(
            status_code=401,
            code="INVALID_TOKEN",
            message="Token không chứa định danh người dùng.",
        )

    try:
        user_uuid = uuid.UUID(user_id_str)
    except ValueError:
        raise AppException(
            status_code=401,
            code="INVALID_TOKEN",
            message="Định danh người dùng trong token không hợp lệ.",
        )

    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()
    if not user:
        raise AppException(
            status_code=401,
            code="USER_NOT_FOUND",
            message="Người dùng không tồn tại hoặc đã bị xóa.",
        )

    token_version = payload.get("credential_version")
    if token_version is None or token_version != user.credential_version:
        raise AppException(
            status_code=401,
            code="TOKEN_INVALIDATED",
            message="Phiên đăng nhập đã hết hiệu lực do mật khẩu đã được thay đổi. Vui lòng đăng nhập lại.",
        )

    # Attach user to request state for rate limiting and logging
    request.state.user = user
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Blocks access to business endpoints (F1-F5) if must_change_password=True."""
    if current_user.must_change_password:
        raise AppException(
            status_code=403,
            code="PASSWORD_CHANGE_REQUIRED",
            message="Tài khoản bắt buộc phải đổi mật khẩu trước khi sử dụng các chức năng hệ thống.",
        )
    return current_user


async def get_current_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Enforces admin role for admin endpoints."""
    if current_user.role != "admin":
        raise AppException(
            status_code=403,
            code="FORBIDDEN",
            message="Bạn không có quyền quản trị để thực hiện thao tác này.",
        )
    return current_user


def verify_owner(resource_owner_id: uuid.UUID, current_user: User) -> None:
    """Enforces strict owner isolation: returns 404 to avoid leaking existence of another owner's resource."""
    if resource_owner_id != current_user.id:
        raise AppException(
            status_code=404,
            code="RESOURCE_NOT_FOUND",
            message="Tài nguyên không tồn tại hoặc bạn không có quyền truy cập.",
        )
