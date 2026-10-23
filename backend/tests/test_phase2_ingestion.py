import os
import io
import uuid
import pytest
import pytest_asyncio
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from app.core.config import settings
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.user import User
from app.services.extractor import extract_content, compute_sha256, detect_file_type
from app.services.chunker import split_text_hierarchical, estimate_token_count
from app.services.chroma import chroma_service, ChromaService
from app.services.ai_client import ai_client, AIClient
from app.services.ingestion import run_ingestion_pipeline


@pytest.mark.asyncio
async def test_smoke_test_embedding_768_dim():
    """AC: Smoke test tối thiểu về kết nối và embedding 768 chiều."""
    res = await ai_client.smoke_test()
    assert res["status"] == "connected"
    assert res["dimension"] == 768
    assert res["expected_dimension"] == 768
    assert res["smoke_test_passed"] is True


@pytest.mark.asyncio
async def test_single_chunk_document_ingestion(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC: Tài liệu ngắn (< 800 tokens) tạo đúng 1 chunk, loại bỏ quy tắc >= 3 chunks; đạt READY."""
    # Teacher login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherSecret123"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # First change password so user is active
    await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"},
    )
    # Login again with new password
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"},
    )
    headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    short_content = (
        "Hệ thống tạo đề thi tự động sử dụng RAG và Large Language Models. "
        "Đây là một học liệu ngắn gọn với nội dung dưới 800 token để kiểm tra quy tắc một chunk duy nhất."
    )
    file_bytes = short_content.encode("utf-8")

    # Upload TXT file
    files = {"file": ("short_lesson.txt", io.BytesIO(file_bytes), "text/plain")}
    data = {"title": "Học liệu ngắn 1 chunk"}

    upload_resp = await client.post("/api/v1/documents/upload", headers=headers, files=files, data=data)
    assert upload_resp.status_code == 202
    doc_id = upload_resp.json()["document_id"]

    # Run ingestion pipeline directly to test processing
    doc = await run_ingestion_pipeline(
        document_id=uuid.UUID(doc_id),
        owner_id=create_test_teacher.id,
        db=db_session,
    )

    assert doc.status == "READY"
    assert doc.extraction_error is None

    # Verify PostgreSQL chunks: exactly 1 chunk!
    stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
    res = await db_session.execute(stmt)
    chunks = res.scalars().all()
    assert len(chunks) == 1, f"Kỳ vọng đúng 1 chunk nhưng nhận được {len(chunks)}"

    chunk = chunks[0]
    assert chunk.chunk_index == 0
    assert chunk.token_count > 0
    assert chunk.embedding_dimension == 768
    assert chunk.content == short_content

    # Offset source check: raw_text[char_start:char_end] == chunk.content
    assert short_content[chunk.char_start:chunk.char_end] == chunk.content

    # Verify ChromaDB vector exists
    vector_count = chroma_service.count_vectors(create_test_teacher.id, doc.id)
    assert vector_count == 1


@pytest.mark.asyncio
async def test_multi_chapter_document_and_offset_traceability(clean_tables, db_session: AsyncSession, create_test_teacher):
    """AC: Tài liệu nhiều chương phân đoạn với overlap, kiểm chứng offset Unicode khớp 100% với văn bản gốc."""
    # Generate multi-paragraph chapters text
    chapters = []
    for i in range(1, 6):
        ch_text = (
            f"Chương {i}: Nguyên lý thiết kế phần mềm hiện đại và kiến trúc vi dịch vụ.\n"
            f"Nội dung chương {i} thảo luận về các mẫu thiết kế và các chuẩn kiểm thử phần mềm tự động. "
            f"Một hệ thống tốt phải có khả năng kiểm soát toàn vẹn dữ liệu, xử lý đồng thời và cô lập tài nguyên giữa các người dùng. "
            f"Đặc biệt, việc lưu trữ và lập chỉ mục cần đảm bảo tính nhất quán giữa cơ sở dữ liệu quan hệ và cơ sở dữ liệu vector. "
            f"Kết thúc phần tổng quan của chương {i}.\n\n"
        ) * 4  # Repeats to exceed target chunk size
        chapters.append(ch_text)

    full_text = "\n".join(chapters)
    file_bytes = full_text.encode("utf-8")
    content_hash = compute_sha256(file_bytes)

    # Save to disk
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    doc_id = uuid.uuid4()
    file_path = os.path.join(settings.UPLOAD_DIR, f"{doc_id}.txt")
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    doc = Document(
        id=doc_id,
        owner_id=create_test_teacher.id,
        title="Tài liệu giáo trình nhiều chương",
        file_type="txt",
        file_path=file_path,
        file_size_bytes=len(file_bytes),
        content_sha256=content_hash,
        page_count=1,
        status="PROCESSING",
    )
    db_session.add(doc)
    await db_session.commit()

    # Process ingestion
    ready_doc = await run_ingestion_pipeline(
        document_id=doc_id,
        owner_id=create_test_teacher.id,
        db=db_session,
    )
    assert ready_doc.status == "READY"

    # Query chunks
    stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index.asc())
    res = await db_session.execute(stmt)
    chunks = res.scalars().all()

    assert len(chunks) > 1, f"Tài liệu dài phải có nhiều chunks, nhưng có {len(chunks)}"

    # CRITICAL AC: Exact offset verification on every chunk
    for c in chunks:
        sliced_text = full_text[c.char_start:c.char_end]
        assert sliced_text == c.content, (
            f"Chunk {c.chunk_index} offset lệch: sliced_text!=chunk.content"
        )
        assert c.embedding_dimension == 768
        assert c.indexed_at is not None

    # Check ChromaDB vectors count matches PostgreSQL chunks count exactly
    v_count = chroma_service.count_vectors(create_test_teacher.id, doc_id)
    assert v_count == len(chunks)


@pytest.mark.asyncio
async def test_scanned_pdf_no_text_layer_fails_gracefully(clean_tables, db_session: AsyncSession, create_test_teacher):
    """AC: PDF scan không có text layer (văn bản < 100 ký tự hợp lệ) -> EXTRACTION_FAILED, không gọi OCR."""
    # Construct a minimal valid PDF without text layer (dummy scan)
    # A blank PDF structure
    minimal_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n0000000052 00000 n\n0000000108 00000 n\n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n"
    )

    doc_id = uuid.uuid4()
    file_path = os.path.join(settings.UPLOAD_DIR, f"{doc_id}.pdf")
    with open(file_path, "wb") as f:
        f.write(minimal_pdf)

    doc = Document(
        id=doc_id,
        owner_id=create_test_teacher.id,
        title="Tài liệu scan không chữ",
        file_type="pdf",
        file_path=file_path,
        file_size_bytes=len(minimal_pdf),
        content_sha256=compute_sha256(minimal_pdf),
        page_count=1,
        status="PROCESSING",
    )
    db_session.add(doc)
    await db_session.commit()

    # Process ingestion
    failed_doc = await run_ingestion_pipeline(
        document_id=doc_id,
        owner_id=create_test_teacher.id,
        db=db_session,
    )

    assert failed_doc.status == "EXTRACTION_FAILED"
    assert "dưới ngưỡng tối thiểu 100 ký tự" in failed_doc.extraction_error

    # Ensure no chunks or ChromaDB vectors were created
    stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
    res = await db_session.execute(stmt)
    assert len(res.scalars().all()) == 0
    assert chroma_service.count_vectors(create_test_teacher.id, doc_id) == 0


@pytest.mark.asyncio
async def test_file_upload_validations(client: httpx.AsyncClient, clean_tables, create_test_teacher):
    """Kiểm tra validation upload: tệp quá 20 MiB -> 413, sai định dạng -> 415, trùng lặp -> 409."""
    # Active teacher login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherSecret123"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"},
    )
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"},
    )
    headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # 1. Invalid file format / signature (.exe masquerading as .pdf) -> 415
    fake_pdf = b"NOT_A_REAL_PDF_HEADER_SOMETHING_ELSE"
    files = {"file": ("malicious.pdf", io.BytesIO(fake_pdf), "application/pdf")}
    resp_415 = await client.post("/api/v1/documents/upload", headers=headers, files=files)
    assert resp_415.status_code == 415
    assert resp_415.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"

    # 2. Oversize file (> 20 MiB) -> 413
    oversize_bytes = b"0" * (settings.MAX_DOCUMENT_SIZE_BYTES + 10)
    files = {"file": ("large.txt", io.BytesIO(oversize_bytes), "text/plain")}
    resp_413 = await client.post("/api/v1/documents/upload", headers=headers, files=files)
    assert resp_413.status_code == 413
    assert resp_413.json()["code"] == "FILE_TOO_LARGE"

    # 3. Valid file upload
    valid_text = ("Nội dung học liệu hợp lệ để kiểm tra upload và chống trùng lặp. " * 5).encode("utf-8")
    files = {"file": ("valid_doc.txt", io.BytesIO(valid_text), "text/plain")}
    resp_202 = await client.post("/api/v1/documents/upload", headers=headers, files=files)
    assert resp_202.status_code == 202

    # 4. Duplicate upload of identical file by same teacher -> 409
    files_dup = {"file": ("valid_doc_dup.txt", io.BytesIO(valid_text), "text/plain")}
    resp_409 = await client.post("/api/v1/documents/upload", headers=headers, files=files_dup)
    assert resp_409.status_code == 409
    assert resp_409.json()["code"] == "DUPLICATE_DOCUMENT"


@pytest.mark.asyncio
async def test_owner_isolation_for_documents(client: httpx.AsyncClient, clean_tables, db_session: AsyncSession):
    """User B không thể đọc tài liệu hoặc chunks của User A -> trả về 404."""
    user_a = User(
        email="owner_a@example.com",
        full_name="User A",
        password_hash=ai_client._generate_deterministic_mock_vector("pwd")[0],  # dummy
        role="teacher",
        must_change_password=False,
    )
    user_b = User(
        email="owner_b@example.com",
        full_name="User B",
        password_hash=ai_client._generate_deterministic_mock_vector("pwd")[0],
        role="teacher",
        must_change_password=False,
    )
    from app.core.security import hash_password
    user_a.password_hash = hash_password("PassA123456789")
    user_b.password_hash = hash_password("PassB123456789")
    db_session.add_all([user_a, user_b])
    await db_session.commit()
    await db_session.refresh(user_a)
    await db_session.refresh(user_b)

    # Create document owned by A
    doc_a = Document(
        owner_id=user_a.id,
        title="Tài liệu riêng của A",
        file_type="txt",
        file_path="/tmp/doc_a.txt",
        file_size_bytes=100,
        content_sha256="sha_a_unique",
        status="READY",
    )
    db_session.add(doc_a)
    await db_session.commit()
    await db_session.refresh(doc_a)

    # Login as User B
    login_b = await client.post("/api/v1/auth/login", json={"email": "owner_b@example.com", "password": "PassB123456789"})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # User B accesses User A's document -> 404
    resp_doc = await client.get(f"/api/v1/documents/{doc_a.id}", headers=headers_b)
    assert resp_doc.status_code == 404

    # User B accesses User A's chunks -> 404
    resp_chunks = await client.get(f"/api/v1/documents/{doc_a.id}/chunks", headers=headers_b)
    assert resp_chunks.status_code == 404
