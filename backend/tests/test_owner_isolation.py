import pytest
import uuid
import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.core.database import get_db
from app.api.deps import get_current_user, get_current_active_user, verify_owner
from app.models.user import User
from app.core.security import hash_password

# Add a mock business route for ownership and active user validation
mock_router = APIRouter(prefix="/api/v1/test-mock", tags=["test-mock"])


@mock_router.get("/business-feature")
async def mock_business_feature(
    current_user: User = Depends(get_current_active_user),
):
    return {"status": "ok", "user": current_user.email}


@mock_router.get("/documents/{doc_owner_id}")
async def mock_get_document(
    doc_owner_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
):
    # Enforces owner check: returns 404 if not owner
    verify_owner(doc_owner_id, current_user)
    return {"status": "ok", "doc_owner_id": str(doc_owner_id)}


app.include_router(mock_router)


@pytest.mark.asyncio
async def test_must_change_password_blocks_business_feature(client: httpx.AsyncClient, clean_tables, db_session: AsyncSession):
    """Giảng viên có must_change_password=True bị chặn khi gọi tính năng nghiệp vụ -> 403."""
    teacher = User(
        email="teacher_must_change@example.com",
        full_name="GV Phải Đổi Pass",
        password_hash=hash_password("TempPassword123"),
        role="teacher",
        must_change_password=True,
        credential_version=1,
    )
    db_session.add(teacher)
    await db_session.commit()

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "teacher_must_change@example.com", "password": "TempPassword123"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Access business endpoint -> 403 PASSWORD_CHANGE_REQUIRED
    resp = await client.get("/api/v1/test-mock/business-feature", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == "PASSWORD_CHANGE_REQUIRED"


@pytest.mark.asyncio
async def test_owner_isolation_returns_404(client: httpx.AsyncClient, clean_tables, db_session: AsyncSession):
    """User A truy cập tài nguyên của User B trả về 404 (không lộ sự tồn tại)."""
    # Create User A
    user_a = User(
        email="user_a@example.com",
        full_name="User A",
        password_hash=hash_password("PasswordA12345"),
        role="teacher",
        must_change_password=False,
        credential_version=1,
    )
    # Create User B
    user_b = User(
        email="user_b@example.com",
        full_name="User B",
        password_hash=hash_password("PasswordB12345"),
        role="teacher",
        must_change_password=False,
        credential_version=1,
    )
    db_session.add_all([user_a, user_b])
    await db_session.commit()
    await db_session.refresh(user_a)
    await db_session.refresh(user_b)

    # Login User A
    login_a = await client.post(
        "/api/v1/auth/login",
        json={"email": "user_a@example.com", "password": "PasswordA12345"},
    )
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    # User A accesses User A's own document -> 200 OK
    own_resp = await client.get(f"/api/v1/test-mock/documents/{user_a.id}", headers=headers_a)
    assert own_resp.status_code == 200

    # User A accesses User B's document -> 404 RESOURCE_NOT_FOUND (strictly 404, not 403)
    other_resp = await client.get(f"/api/v1/test-mock/documents/{user_b.id}", headers=headers_a)
    assert other_resp.status_code == 404
    assert other_resp.json()["code"] == "RESOURCE_NOT_FOUND"
