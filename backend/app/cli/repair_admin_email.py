"""Repair an invalid bootstrap admin email without changing the account or password."""
import asyncio
import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.core.security import verify_password
from app.models.user import User


async def repair_admin_email(new_email: str, current_password: str, db_url: str | None = None) -> bool:
    try:
        new_email = str(TypeAdapter(EmailStr).validate_python(new_email.strip()))
    except ValidationError:
        print("[LỖI] Email mới không hợp lệ.")
        return False

    engine = create_async_engine(db_url or settings.DATABASE_URL, echo=False)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            admins = (await session.execute(select(User).where(User.role == "admin"))).scalars().all()
            if len(admins) != 1:
                print("[LỖI] Cần đúng một tài khoản admin để sửa tự động.")
                return False
            admin = admins[0]
            try:
                TypeAdapter(EmailStr).validate_python(admin.email)
                print("[LỖI] Email admin hiện tại đã hợp lệ; không cần sửa bằng lệnh này.")
                return False
            except ValidationError:
                pass
            if not verify_password(current_password, admin.password_hash):
                print("[LỖI] Mật khẩu admin hiện tại không đúng.")
                return False
            taken = (await session.execute(select(User.id).where(User.email == new_email))).scalar_one_or_none()
            if taken is not None:
                print("[LỖI] Email mới đã được dùng bởi tài khoản khác.")
                return False
            admin.email = new_email
            admin.credential_version += 1
            await session.commit()
            print("[THÀNH CÔNG] Đã sửa email admin. Hãy đăng nhập lại bằng email mới.")
            return True
    finally:
        await engine.dispose()


def main() -> None:
    new_email = input("Nhập email admin mới (ví dụ ten@truong.edu.vn): ").strip()
    password = getpass.getpass("Nhập mật khẩu admin đã tạo: ")
    if not asyncio.run(repair_admin_email(new_email, password)):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
