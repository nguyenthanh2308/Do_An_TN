import asyncio
import argparse
import getpass
import sys
import os

# Add backend directory to path if needed
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select
from pydantic import EmailStr, TypeAdapter, ValidationError
from app.core.config import settings
from app.core.security import hash_password, validate_password_strength
from app.models.user import User


async def bootstrap_admin(email: str, full_name: str, password: str, db_url: str = None) -> bool:
    try:
        email = str(TypeAdapter(EmailStr).validate_python(email.strip()))
    except ValidationError:
        print("[LỖI] Email quản trị viên phải là địa chỉ hợp lệ, ví dụ admin@example.com.")
        return False

    url = db_url or settings.DATABASE_URL
    engine = create_async_engine(url, echo=False)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Check if an admin already exists
        result = await session.execute(select(User).where(User.role == "admin"))
        existing_admin = result.first()
        if existing_admin:
            print("[CẢNH BÁO] Hệ thống đã tồn tại tài khoản quản trị viên (Admin). Lệnh bootstrap chỉ được thực hiện một lần.")
            await engine.dispose()
            return False

        # Check if email is already taken
        result = await session.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            print(f"[LỖI] Email {email} đã tồn tại trong hệ thống.")
            await engine.dispose()
            return False

        # Validate password
        try:
            validate_password_strength(password)
        except Exception as e:
            print(f"[LỖI] {str(e)}")
            await engine.dispose()
            return False

        pwd_hash = hash_password(password)
        admin = User(
            email=email,
            full_name=full_name,
            password_hash=pwd_hash,
            role="admin",
            must_change_password=False,
            credential_version=1,
        )
        session.add(admin)
        await session.commit()
        print(f"[THÀNH CÔNG] Đã khởi tạo thành công tài khoản quản trị viên đầu tiên: {email}")

    await engine.dispose()
    return True


def main():
    parser = argparse.ArgumentParser(description="Khởi tạo tài khoản quản trị viên đầu tiên (Bootstrap Admin)")
    parser.add_argument("--email", type=str, help="Email của quản trị viên")
    parser.add_argument("--full-name", type=str, help="Họ và tên quản trị viên")
    parser.add_argument("--password", type=str, help="Mật khẩu quản trị viên (12-72 bytes)")
    parser.add_argument("--db-url", type=str, default=None, help="Tùy chọn ghi đè URL database (cho testing)")

    args = parser.parse_args()

    email = args.email
    full_name = args.full_name
    password = args.password

    if not email:
        email = input("Nhập email quản trị viên: ").strip()
    if not full_name:
        full_name = input("Nhập họ và tên quản trị viên: ").strip()
    if not password:
        password = getpass.getpass("Nhập mật khẩu quản trị viên (tối thiểu 12 ký tự): ").strip()

    if not email or not full_name or not password:
        print("[LỖI] Email, họ tên và mật khẩu không được để trống.")
        sys.exit(1)

    success = asyncio.run(bootstrap_admin(email, full_name, password, args.db_url))
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
