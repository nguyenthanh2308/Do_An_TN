import asyncio
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import pytest
import pytest_asyncio
import uuid
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from app.core.config import settings

# Force DATABASE_URL to TEST_DATABASE_URL for all tests
settings.DATABASE_URL = settings.TEST_DATABASE_URL

from app.core.database import get_db, get_engine, get_session_factory
from app.core.security import hash_password
from app.core.rate_limiter import limiter
from app.services.generation_fallback import BUDGETS, COOLDOWNS
from app.models.base import Base
from app.models.user import User
from app.main import app

# Use TEST_DATABASE_URL for all tests with NullPool to prevent asyncpg concurrency conflicts
test_engine = create_async_engine(settings.TEST_DATABASE_URL, poolclass=NullPool, echo=False)
TestingSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(autouse=True)
async def reset_rate_limiter():
    """Resets slowapi rate limiter between tests so tests don't pollute each other's limits."""
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture(autouse=True)
def isolate_transport_tests_from_semantic_review(monkeypatch):
    # Semantic-gate tests opt in explicitly; legacy HTTP fixtures represent only
    # generation responses and must never accidentally call a real reviewer.
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-gemini-key")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "NINEROUTER_FALLBACK_ENABLED", False)


@pytest.fixture(autouse=True)
def reset_generation_provider_state():
    """Keep provider quota/cooldown simulations independent between tests."""
    BUDGETS.clear()
    COOLDOWNS.clear()
    yield
    BUDGETS.clear()
    COOLDOWNS.clear()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def init_test_db():
    # Make sure tables are created in test database
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    async with TestingSessionLocal() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def clean_tables():
    """Cleans all 8 tables in reverse foreign key order to respect RESTRICT constraints."""
    tables_to_clean = [
        "answers",
        "question_sources",
        "questions",
        "exams",
        "generation_jobs",
        "document_chunks",
        "documents",
        "users",
    ]
    async with TestingSessionLocal() as session:
        for tbl in tables_to_clean:
            await session.execute(text(f"DELETE FROM {tbl};"))
        await session.commit()
    yield
    async with TestingSessionLocal() as session:
        for tbl in tables_to_clean:
            await session.execute(text(f"DELETE FROM {tbl};"))
        await session.commit()


@pytest_asyncio.fixture
async def client() -> httpx.AsyncClient:
    async def override_get_db():
        async with TestingSessionLocal() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db] = override_get_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def create_test_admin() -> User:
    async with TestingSessionLocal() as session:
        admin = User(
            email="test_admin@example.com",
            full_name="Quản Trị Viên Test",
            password_hash=hash_password("AdminSecret123"),
            role="admin",
            must_change_password=False,
            credential_version=1,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        return admin


@pytest_asyncio.fixture
async def create_test_teacher() -> User:
    async with TestingSessionLocal() as session:
        teacher = User(
            email="test_teacher@example.com",
            full_name="Giảng Viên Test",
            password_hash=hash_password("TeacherSecret123"),
            role="teacher",
            must_change_password=True,
            credential_version=1,
        )
        session.add(teacher)
        await session.commit()
        await session.refresh(teacher)
        return teacher
