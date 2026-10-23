import uuid
import pytest
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.user import User
from app.services.extractor import compute_sha256
from app.services.ingestion import run_ingestion_pipeline
from app.services.chroma import chroma_service, RetrievedCandidate
from app.services.rag.retriever import broad_retriever, IndexInconsistentError, ContextNotFoundError
from app.services.rag.planner import topic_planner
from app.services.rag.budget import token_budget_manager, TokenBudgetManager, TokenBudgetUnverifiedError


@pytest.mark.asyncio
async def test_topic_planner_single_and_multi_chunk(create_test_teacher, db_session: AsyncSession):
    """Kiểm tra TopicPlanner tạo truy vấn chủ đề đúng cho cả tài liệu 1 chunk và nhiều chunks."""
    doc = Document(
        id=uuid.uuid4(),
        owner_id=create_test_teacher.id,
        title="Lập trình Mạng Căn Bản",
        file_type="txt",
        file_path="/tmp/test.txt",
        file_size_bytes=100,
        content_sha256="sha123",
        status="READY",
    )

    # Case 1: 1 chunk
    chunk1 = DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content="Giao thức TCP và UDP trong mô hình OSI và kiến trúc Internet.",
        token_count=15,
        char_start=0,
        char_end=60,
        content_sha256="csha1",
        vector_id=str(uuid.uuid4()),
        embedding_model=settings.GEMINI_EMBEDDING_MODEL,
        embedding_dimension=768,
    )
    queries_single = topic_planner.plan_topics(doc, [chunk1])
    assert len(queries_single) >= 1
    assert "Lập trình Mạng Căn Bản" in queries_single[0]

    # Case 2: Multi-chunk
    chunks_multi = [
        chunk1,
        DocumentChunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            chunk_index=1,
            content="Chương 2: Lập trình Socket trong ngôn ngữ Python và xử lý đa luồng.",
            token_count=20,
            char_start=61,
            char_end=130,
            content_sha256="csha2",
            vector_id=str(uuid.uuid4()),
            embedding_model=settings.GEMINI_EMBEDDING_MODEL,
            embedding_dimension=768,
        ),
    ]
    queries_multi = topic_planner.plan_topics(doc, chunks_multi)
    assert len(queries_multi) >= 2


@pytest.mark.asyncio
async def test_broad_retrieval_and_index_inconsistent_error(clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC: Nếu PostgreSQL có chunks nhưng ChromaDB thiếu/mất vectors -> INDEX_INCONSISTENT."""
    doc_id = uuid.uuid4()
    content_text = (
        "Chương 1: Khái niệm RAG và Large Language Models.\n"
        "Chương 2: Cơ chế chunking và semantic similarity search.\n"
        "Chương 3: Kiểm chứng trích dẫn nguyên văn bằng evidence_quote.\n"
    ) * 3
    file_bytes = content_text.encode("utf-8")
    content_hash = compute_sha256(file_bytes)

    file_path = f"uploads/{doc_id}.txt"
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    doc = Document(
        id=doc_id,
        owner_id=create_test_teacher.id,
        title="Tài liệu kiểm thử RAG",
        file_type="txt",
        file_path=file_path,
        file_size_bytes=len(file_bytes),
        content_sha256=content_hash,
        status="PROCESSING",
    )
    db_session.add(doc)
    await db_session.commit()

    # 1. Ingest successfully
    await run_ingestion_pipeline(doc_id, create_test_teacher.id, db=db_session)

    # 2. Broad retrieval succeeds
    candidates = await broad_retriever.retrieve_broad_context(
        document_id=doc_id,
        owner_id=create_test_teacher.id,
        db=db_session,
        candidate_k=20,
    )
    assert len(candidates) > 0
    # Check that candidates are ranked by cosine similarity descending
    for i in range(len(candidates) - 1):
        assert candidates[i].cosine_similarity >= candidates[i + 1].cosine_similarity

    # 3. Simulate missing/corrupted vector index in ChromaDB
    chroma_service.delete_document_vectors(create_test_teacher.id, doc_id)

    # 4. Now broad_retriever must raise IndexInconsistentError (not ContextNotFound, not silent fallback!)
    with pytest.raises(IndexInconsistentError) as exc_info:
        await broad_retriever.retrieve_broad_context(
            document_id=doc_id,
            owner_id=create_test_teacher.id,
            db=db_session,
        )
    assert "INDEX_INCONSISTENT" in str(exc_info.value.code)


@pytest.mark.asyncio
async def test_retry_index_api_flow(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC: API retry-index chỉ cho phép khi trạng thái là ERROR/EXTRACTION_FAILED, chuyển PROCESSING và phục hồi READY."""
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
        json={"current_password": "TeacherSecret123", "new_password": "NewTeacherSecret123"},
    )
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "test_teacher@example.com", "password": "NewTeacherSecret123"},
    )
    headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Create a document in ERROR state
    doc_id = uuid.uuid4()
    content_text = "Nội dung học liệu phục vụ kiểm tra luồng retry-index khi gặp sự cố." * 5
    file_bytes = content_text.encode("utf-8")
    file_path = f"uploads/{doc_id}.txt"
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    doc_err = Document(
        id=doc_id,
        owner_id=create_test_teacher.id,
        title="Tài liệu bị lỗi trước đó",
        file_type="txt",
        file_path=file_path,
        file_size_bytes=len(file_bytes),
        content_sha256=compute_sha256(file_bytes),
        status="ERROR",
        extraction_error="PROCESS_INTERRUPTED: Backend restarted during indexing.",
    )
    db_session.add(doc_err)
    await db_session.commit()

    # Call retry-index API
    retry_resp = await client.post(f"/api/v1/documents/{doc_id}/retry-index", headers=headers)
    assert retry_resp.status_code == 202
    assert retry_resp.json()["status"] == "PROCESSING"

    # Execute ingestion pipeline
    ready_doc = await run_ingestion_pipeline(doc_id, create_test_teacher.id, db=db_session)
    assert ready_doc.status == "READY"
    assert ready_doc.extraction_error is None

    # Calling retry-index on READY document returns 409 Conflict
    conflict_resp = await client.post(f"/api/v1/documents/{doc_id}/retry-index", headers=headers)
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["code"] == "INVALID_STATE_FOR_RETRY"


@pytest.mark.asyncio
async def test_context_not_found_when_empty_or_no_match(clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC: Khi không tìm được context làm căn cứ -> CONTEXT_NOT_FOUND, không kết luận thiếu kiến thức."""
    non_existent_doc_id = uuid.uuid4()
    with pytest.raises(ContextNotFoundError) as exc_info:
        await broad_retriever.retrieve_broad_context(
            document_id=non_existent_doc_id,
            owner_id=create_test_teacher.id,
            db=db_session,
        )
    assert exc_info.value.code == "CONTEXT_NOT_FOUND"


@pytest.mark.asyncio
async def test_dynamic_token_budget_manager():
    """AC: Quản lý ngân sách token động, không cắt xén chunk âm thầm, kiểm tra TOKEN_BUDGET_UNVERIFIED."""
    mgr = TokenBudgetManager(
        max_total_tokens=4000,
        system_prompt_tokens=500,
        schema_instructions_tokens=500,
        reserved_completion_tokens=1000,
        safety_headroom_tokens=500,
    )
    alloc = mgr.get_budget_allocation()
    # 4000 - (500 + 500 + 1000 + 500) = 1500 available for context
    assert alloc.available_context_tokens == 1500

    # Create dummy candidates
    # Chunk A: ~400 tokens (approx 1400 chars)
    # Chunk B: ~800 tokens (approx 2800 chars)
    # Chunk C: ~500 tokens (approx 1750 chars)
    cand_a = RetrievedCandidate(
        chunk_id=uuid.uuid4(),
        chunk_index=0,
        content="A" * 1400,
        cosine_similarity=0.95,
        metadata={},
    )
    cand_b = RetrievedCandidate(
        chunk_id=uuid.uuid4(),
        chunk_index=1,
        content="B" * 2800,
        cosine_similarity=0.90,
        metadata={},
    )
    cand_c = RetrievedCandidate(
        chunk_id=uuid.uuid4(),
        chunk_index=2,
        content="C" * 1750,
        cosine_similarity=0.85,
        metadata={},
    )

    # Candidates total tokens: ~400 + ~800 + ~500 = 1700 > 1500
    # Should select cand_a + cand_b (~1200 tokens <= 1500), and NOT cand_c
    selected, total_tok = mgr.select_context_chunks([cand_a, cand_b, cand_c])
    assert len(selected) == 2
    assert selected[0] == cand_a
    assert selected[1] == cand_b
    # Confirm chunks were NOT truncated
    assert len(selected[0].content) == 1400
    assert len(selected[1].content) == 2800

    # Test TOKEN_BUDGET_UNVERIFIED when max_tokens is invalid / unverified
    invalid_mgr = TokenBudgetManager(max_total_tokens=0)
    with pytest.raises(TokenBudgetUnverifiedError):
        invalid_mgr.get_budget_allocation()
