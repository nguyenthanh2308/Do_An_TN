import pytest
import uuid
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.user import User
from app.cli.bootstrap_admin import bootstrap_admin
from app.cli.repair_admin_email import repair_admin_email
from app.core.config import settings
from app.core.security import hash_password, verify_password


@pytest.mark.asyncio
async def test_health_check(client: httpx.AsyncClient):
    """AC P1-T1: Endpoint GET /health trả về 200 OK cùng thông tin version và database status."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["version"] == settings.VERSION
    assert data["database"] == "connected"


@pytest.mark.asyncio
async def test_bootstrap_admin_once(db_session: AsyncSession, clean_tables):
    """AC P1-T3: Lệnh bootstrap tạo admin đầu tiên một lần, chặn tạo admin thứ hai."""
    res1 = await bootstrap_admin(
        email="root_admin@example.com",
        full_name="Root Administrator",
        password="AdminSuperSecret123",
        db_url=settings.TEST_DATABASE_URL,
    )
    assert res1 is True

    # Check user in DB
    result = await db_session.execute(select(User).where(User.email == "root_admin@example.com"))
    admin = result.scalar_one_or_none()
    assert admin is not None
    assert admin.role == "admin"
    assert admin.must_change_password is False

    # Second bootstrap must fail
    res2 = await bootstrap_admin(
        email="second_admin@example.com",
        full_name="Second Admin",
        password="AdminSuperSecret456",
        db_url=settings.TEST_DATABASE_URL,
    )
    assert res2 is False


@pytest.mark.asyncio
async def test_bootstrap_rejects_email_without_domain(db_session: AsyncSession, clean_tables):
    result = await bootstrap_admin("admin", "Admin", "AdminSuperSecret123", settings.TEST_DATABASE_URL)
    assert result is False
    admins = (await db_session.execute(select(User).where(User.role == "admin"))).scalars().all()
    assert admins == []


@pytest.mark.asyncio
async def test_repair_legacy_admin_email_requires_existing_password(db_session: AsyncSession, clean_tables):
    account = User(email="admin", full_name="Admin", password_hash=hash_password("AdminSuperSecret123"),
                   role="admin", must_change_password=False, credential_version=1)
    db_session.add(account)
    await db_session.commit()
    assert not await repair_admin_email("admin@example.com", "wrong-password", settings.TEST_DATABASE_URL)
    assert not await repair_admin_email("admin", "AdminSuperSecret123", settings.TEST_DATABASE_URL)
    assert await repair_admin_email("admin@example.com", "AdminSuperSecret123", settings.TEST_DATABASE_URL)
    await db_session.refresh(account)
    assert account.email == "admin@example.com"
    assert account.credential_version == 2
    assert verify_password("AdminSuperSecret123", account.password_hash)
    assert not await repair_admin_email("other@example.com", "AdminSuperSecret123", settings.TEST_DATABASE_URL)


@pytest.mark.asyncio
async def test_admin_create_and_list_teachers(client: httpx.AsyncClient, clean_tables, create_test_admin):
    """AC P1-T3: Admin tạo teacher thành công trả 201 không có mật khẩu; email trùng 409; teacher gọi admin API trả 403."""
    # 1. Login as admin
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_admin@example.com", "password": "AdminSecret123"},
    )
    assert login_resp.status_code == 200
    admin_token = login_resp.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 2. Admin creates teacher
    create_resp = await client.post(
        "/api/v1/admin/teachers",
        headers=admin_headers,
        json={
            "email": "teacher1@example.com",
            "full_name": "Nguyen Van A",
            "temporary_password": "TempPassword123",
        },
    )
    assert create_resp.status_code == 201
    teacher_data = create_resp.json()
    assert teacher_data["email"] == "teacher1@example.com"
    assert teacher_data["role"] == "teacher"
    assert teacher_data["must_change_password"] is True
    # Secret protection: response must NOT contain password or password_hash
    assert "password" not in teacher_data
    assert "password_hash" not in teacher_data
    assert "temporary_password" not in teacher_data

    # 3. Duplicate email returns 409
    dup_resp = await client.post(
        "/api/v1/admin/teachers",
        headers=admin_headers,
        json={
            "email": "teacher1@example.com",
            "full_name": "Nguyen Van A Trung",
            "temporary_password": "TempPassword456",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "EMAIL_ALREADY_EXISTS"

    # 4. List teachers
    list_resp = await client.get("/api/v1/admin/teachers?page=1&page_size=10", headers=admin_headers)
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["total"] >= 1
    assert any(t["email"] == "teacher1@example.com" for t in list_data["items"])
    # Ensure password hash is not exposed in list
    for t in list_data["items"]:
        assert "password_hash" not in t

    # 5. Teacher login
    t_login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "teacher1@example.com", "password": "TempPassword123"},
    )
    assert t_login_resp.status_code == 200
    teacher_token = t_login_resp.json()["access_token"]
    teacher_headers = {"Authorization": f"Bearer {teacher_token}"}

    # 6. Teacher calling admin API returns 403 Forbidden
    forbidden_resp = await client.get("/api/v1/admin/teachers", headers=teacher_headers)
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.json()["code"] == "FORBIDDEN"

    unauth_resp = await client.get("/api/v1/admin/teachers")
    assert unauth_resp.status_code == 401


@pytest.mark.asyncio
async def test_teacher_password_change_and_token_invalidation(client: httpx.AsyncClient, clean_tables, create_test_teacher):
    """AC P1-T3: Teacher mới bị chặn đến khi đổi mật khẩu, JWT cũ bị từ chối sau đổi/đặt lại."""
    # 1. Login with temporary password
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherSecret123"},
    )
    assert login_resp.status_code == 200
    old_token = login_resp.json()["access_token"]
    old_headers = {"Authorization": f"Bearer {old_token}"}

    # 2. Change password with wrong current password -> 401
    wrong_pwd_resp = await client.post(
        "/api/v1/auth/change-password",
        headers=old_headers,
        json={"current_password": "WrongPassword123", "new_password": "NewTeacherSecret123"},
    )
    assert wrong_pwd_resp.status_code == 401
    assert wrong_pwd_resp.json()["code"] == "INVALID_CURRENT_PASSWORD"

    # 3. Change password with too short password (< 12 bytes) -> 422
    short_pwd_resp = await client.post(
        "/api/v1/auth/change-password",
        headers=old_headers,
        json={"current_password": "TeacherSecret123", "new_password": "short"},
    )
    assert short_pwd_resp.status_code == 422

    # 4. Successfully change password
    success_resp = await client.post(
        "/api/v1/auth/change-password",
        headers=old_headers,
        json={"current_password": "TeacherSecret123", "new_password": "NewTeacherSecret123"},
    )
    assert success_resp.status_code == 200

    # 5. Old token is now INVALIDATED (due to credential_version increment)
    invalid_token_resp = await client.post(
        "/api/v1/auth/change-password",
        headers=old_headers,
        json={"current_password": "NewTeacherSecret123", "new_password": "AnotherSecret123"},
    )
    assert invalid_token_resp.status_code == 401
    assert invalid_token_resp.json()["code"] == "TOKEN_INVALIDATED"

    # 6. Login with new password
    new_login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "NewTeacherSecret123"},
    )
    assert new_login_resp.status_code == 200
    assert new_login_resp.json()["must_change_password"] is False


@pytest.mark.asyncio
async def test_admin_reset_teacher_password(client: httpx.AsyncClient, clean_tables, create_test_admin, create_test_teacher):
    """Admin đặt lại mật khẩu tạm thời -> token cũ vô hiệu, must_change_password=True."""
    # Admin login
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_admin@example.com", "password": "AdminSecret123"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Teacher login
    teacher_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherSecret123"},
    )
    teacher_old_token = teacher_login.json()["access_token"]

    # Admin resets password
    reset_resp = await client.post(
        f"/api/v1/admin/teachers/{create_test_teacher.id}/reset-password",
        headers=admin_headers,
        json={"temporary_password": "ResetTeacher123"},
    )
    assert reset_resp.status_code == 200

    # Old token must now be rejected
    check_old_token = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {teacher_old_token}"},
        json={"current_password": "ResetTeacher123", "new_password": "NewPassword123"},
    )
    assert check_old_token.status_code == 401
    assert check_old_token.json()["code"] == "TOKEN_INVALIDATED"

    # Login with reset temporary password -> must_change_password is True
    t_login_after_reset = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "ResetTeacher123"},
    )
    assert t_login_after_reset.status_code == 200
    assert t_login_after_reset.json()["must_change_password"] is True
