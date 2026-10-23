import uuid
from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import hash_password
from app.core.errors import AppException
from app.models.user import User
from app.schemas.teacher import CreateTeacherRequest, ResetPasswordRequest, TeacherResponse
from app.schemas.common import PaginatedResponse
from app.api.deps import get_current_admin_user

router = APIRouter()


@router.post(
    "/teachers",
    response_model=TeacherResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_teacher(
    payload: CreateTeacherRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    # Check email duplicate
    result = await db.execute(select(User).where(User.email == payload.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise AppException(
            status_code=409,
            code="EMAIL_ALREADY_EXISTS",
            message="Email giảng viên đã tồn tại trong hệ thống.",
        )

    pwd_hash = hash_password(payload.temporary_password)
    teacher = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=pwd_hash,
        role="teacher",
        must_change_password=True,
        credential_version=1,
    )
    db.add(teacher)
    await db.commit()
    await db.refresh(teacher)

    return teacher


@router.get(
    "/teachers",
    response_model=PaginatedResponse[TeacherResponse],
)
async def list_teachers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    count_stmt = select(func.count(User.id)).where(User.role == "teacher")
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    offset = (page - 1) * page_size
    stmt = (
        select(User)
        .where(User.role == "teacher")
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    items = result.scalars().all()

    return PaginatedResponse(
        items=[TeacherResponse.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/teachers/{teacher_id}/reset-password",
)
async def reset_teacher_password(
    teacher_id: uuid.UUID,
    payload: ResetPasswordRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == teacher_id, User.role == "teacher"))
    teacher = result.scalar_one_or_none()
    if not teacher:
        raise AppException(
            status_code=404,
            code="TEACHER_NOT_FOUND",
            message="Không tìm thấy giảng viên yêu cầu.",
        )

    new_hash = hash_password(payload.temporary_password)
    teacher.password_hash = new_hash
    teacher.credential_version += 1
    teacher.must_change_password = True

    await db.commit()

    return {
        "message": "Đặt lại mật khẩu tạm thời thành công.",
    }
