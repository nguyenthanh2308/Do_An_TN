import pytest
import subprocess
import sys
import uuid
import os
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import settings
from app.models.user import User
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.question import Question


@pytest.mark.asyncio
async def test_eight_tables_exist(db_session: AsyncSession):
    """AC: Kiểm tra đủ 8 bảng chuẩn trong PostgreSQL theo SYSTEM_ARCHITECTURE v1.3."""
    result = await db_session.execute(
        text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            ORDER BY table_name;
        """)
    )
    tables = [r[0] for r in result.fetchall()]
    expected_tables = [
        "users",
        "documents",
        "document_chunks",
        "generation_jobs",
        "exams",
        "questions",
        "question_sources",
        "answers",
    ]
    for tbl in expected_tables:
        assert tbl in tables, f"Bảng {tbl} không tồn tại trong database!"


@pytest.mark.asyncio
async def test_question_sources_composite_primary_key(db_session: AsyncSession):
    """AC: Bảng question_sources có composite primary key gồm 4 trường."""
    result = await db_session.execute(
        text("""
            SELECT a.attname
            FROM   pg_index i
            JOIN   pg_attribute a ON a.attrelid = i.indrelid
                                 AND a.attnum = ANY(i.indkey)
            WHERE  i.indrelid = 'question_sources'::regclass
            AND    i.indisprimary
            ORDER BY a.attname;
        """)
    )
    pk_cols = [r[0] for r in result.fetchall()]
    expected_cols = sorted(["question_id", "chunk_id", "evidence_start", "evidence_end"])
    assert sorted(pk_cols) == expected_cols, f"PK question_sources sai: {pk_cols}"


@pytest.mark.asyncio
async def test_migration_rollback_on_test_db():
    """AC: Kiểm thử rollback alembic downgrade base và upgrade head trên TEST_DATABASE_URL."""
    database_name = make_url(settings.TEST_DATABASE_URL).database
    if (not database_name or not database_name.startswith("do_an_tn_cb_")
            or os.environ.get("ISOLATED_MIGRATION_TEST_DATABASE") != database_name):
        pytest.skip("Migration rollback requires an explicitly marked disposable QA database.")

    # Downgrade destroys these tables. Never run it when the isolated database
    # contains records, even if an environment marker was supplied.
    engine = create_async_engine(settings.TEST_DATABASE_URL)
    try:
        async with engine.connect() as connection:
            for table in ("answers", "question_sources", "questions", "exams", "generation_jobs",
                          "document_chunks", "documents", "users"):
                count = (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
                if count:
                    pytest.skip("Migration rollback requires empty QA tables.")
    finally:
        await engine.dispose()

    # The session fixture creates tables through SQLAlchemy metadata. Mark the
    # matching schema as Alembic head before testing the downgrade/upgrade.
    cmd_stamp = [sys.executable, "-m", "alembic", "-x", f"db_url={settings.TEST_DATABASE_URL}", "stamp", "head"]
    res_stamp = subprocess.run(cmd_stamp, cwd="C:/Users/MSI/Do_An_TN/backend", capture_output=True, text=True)
    assert res_stamp.returncode == 0, f"Alembic stamp head thất bại: {res_stamp.stderr}"

    cmd_downgrade = [
        sys.executable,
        "-m", "alembic",
        "-x", f"db_url={settings.TEST_DATABASE_URL}",
        "downgrade", "base"
    ]
    res_down = subprocess.run(cmd_downgrade, cwd="C:/Users/MSI/Do_An_TN/backend", capture_output=True, text=True)
    assert res_down.returncode == 0, f"Alembic downgrade base thất bại: {res_down.stderr}"

    cmd_upgrade = [
        sys.executable,
        "-m", "alembic",
        "-x", f"db_url={settings.TEST_DATABASE_URL}",
        "upgrade", "head"
    ]
    res_up = subprocess.run(cmd_upgrade, cwd="C:/Users/MSI/Do_An_TN/backend", capture_output=True, text=True)
    assert res_up.returncode == 0, f"Alembic upgrade head thất bại: {res_up.stderr}"


@pytest.mark.asyncio
async def test_user_role_check_constraint(db_session: AsyncSession, clean_tables):
    """Kiểm tra ràng buộc CHECK role IN ('teacher', 'admin')."""
    user_invalid = User(
        email="invalid_role@example.com",
        full_name="Invalid Role",
        password_hash="anyhash",
        role="student",  # Invalid role
        must_change_password=False,
    )
    db_session.add(user_invalid)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_document_size_check_constraint(db_session: AsyncSession, clean_tables, create_test_teacher):
    """Kiểm tra ràng buộc file_size_bytes > 0 AND <= 20MiB."""
    doc_oversize = Document(
        owner_id=create_test_teacher.id,
        title="Oversize file",
        file_type="pdf",
        file_path="/tmp/test.pdf",
        file_size_bytes=25 * 1024 * 1024,  # 25 MB > 20 MB limit
        content_sha256="dummy_sha256",
        status="PROCESSING",
    )
    db_session.add(doc_oversize)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_chunk_token_count_check_constraint(db_session: AsyncSession, clean_tables, create_test_teacher):
    """Kiểm tra ràng buộc token_count > 0 trên document_chunks."""
    doc = Document(
        owner_id=create_test_teacher.id,
        title="Test doc",
        file_type="pdf",
        file_path="/tmp/test.pdf",
        file_size_bytes=1000,
        content_sha256="dummy_sha256_1",
        status="READY",
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    chunk_invalid = DocumentChunk(
        document_id=doc.id,
        chunk_index=0,
        content="Test content",
        token_count=0,  # Invalid: must be > 0
        char_start=0,
        char_end=12,
        content_sha256="chunk_sha",
        vector_id=str(uuid.uuid4()),
        embedding_model="gemini-embedding-001",
        embedding_dimension=768,
    )
    db_session.add(chunk_invalid)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()
