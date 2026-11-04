import os
import io
import uuid
from datetime import datetime, timezone, timedelta
import pytest
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.job import GenerationJob
from app.models.exam import Exam
from app.models.question import Question
from app.models.answer import Answer
from app.models.question_source import QuestionSource
from app.schemas.question import (
    allocate_questions_by_matrix,
    GeneratedQuestion,
    OptionItem,
    CriterionItem,
    QuestionSourceItem,
)
from app.services.extractor import compute_sha256
from app.services.verifier import evidence_verifier
from app.services.llm_generator import llm_generator, LLMGenerator
from app.services.job_runner import (
    execute_generation_job,
    reconcile_interrupted_jobs_on_startup,
    compute_request_hash,
)
from app.services.ingestion import run_ingestion_pipeline
from app.services.exporter import exporter_service


@pytest.mark.asyncio
async def test_largest_remainder_allocation():
    """AC P4-T1: Request 7 câu với tỷ lệ 40/40/20 được chia chính xác thành 3 trung_binh, 3 kha, 1 gioi."""
    slots = allocate_questions_by_matrix(
        total_questions=7,
        ability_distribution={"trung_binh": 40, "kha": 40, "gioi": 20},
        question_types=["MCQ", "ESSAY"],
    )
    assert len(slots) == 7

    counts = {"trung_binh": 0, "kha": 0, "gioi": 0}
    for s in slots:
        counts[s["ability_level"]] += 1

    assert counts["trung_binh"] == 3
    assert counts["kha"] == 3
    assert counts["gioi"] == 1


@pytest.mark.asyncio
async def test_pydantic_schema_validation_rules():
    """AC P4-T1: Pydantic từ chối MCQ 2 đáp án đúng, FILL_BLANK sai chỗ trống, ESSAY thiếu rubric, Bloom sai."""
    chunk_id = uuid.uuid4()
    dummy_source = QuestionSourceItem(
        chunk_id=chunk_id,
        evidence_quote="Đoạn văn bản trích dẫn nguồn mẫu.",
        evidence_start=0,
        evidence_end=31,
    )

    # 1. MCQ with 2 correct answers -> fails
    with pytest.raises(ValueError) as exc:
        GeneratedQuestion(
            question_type="MCQ",
            ability_level="trung_binh",
            bloom_level="Remember",
            stem="Câu hỏi MCQ lỗi 2 đáp án đúng?",
            options=[
                OptionItem(text="Phương án A", is_correct=True),
                OptionItem(text="Phương án B", is_correct=True),
                OptionItem(text="Phương án C", is_correct=False),
                OptionItem(text="Phương án D", is_correct=False),
            ],
            answer_text="Phương án A",
            explanation="Giải thích",
            sources=[dummy_source],
        )
    assert "đúng 1 đáp án đúng" in str(exc.value)

    # 2. FILL_BLANK without blank marker -> fails
    with pytest.raises(ValueError) as exc:
        GeneratedQuestion(
            question_type="FILL_BLANK",
            ability_level="trung_binh",
            bloom_level="Remember",
            stem="Câu hỏi không có chỗ trống",
            options=[],
            answer_text="đáp án",
            explanation="Giải thích",
            sources=[dummy_source],
        )
    assert "chỗ trống '___'" in str(exc.value)

    # 3. ESSAY without rubric -> fails
    with pytest.raises(ValueError) as exc:
        GeneratedQuestion(
            question_type="ESSAY",
            ability_level="gioi",
            bloom_level="Evaluate",
            stem="Câu hỏi tự luận không có barem chấm điểm?",
            options=[],
            answer_text="Bài làm mẫu",
            explanation="Giải thích",
            rubric=[],  # Empty rubric
            sources=[dummy_source],
        )
    assert "ít nhất 1 tiêu chí" in str(exc.value)

    # 4. Wrong Bloom level for ability level -> fails
    with pytest.raises(ValueError) as exc:
        GeneratedQuestion(
            question_type="TRUE_FALSE",
            ability_level="trung_binh",
            bloom_level="Create",  # Create belongs to 'gioi', not 'trung_binh'
            stem="Phát biểu kiểm tra mức Bloom sai?",
            options=[],
            answer_text="TRUE",
            explanation="Giải thích",
            sources=[dummy_source],
        )
    assert "không hợp lệ cho mức năng lực" in str(exc.value)


@pytest.mark.asyncio
async def test_evidence_quote_verification():
    """AC P4-T3: evidence_quote bịa đặt hoặc lệch offset bị loại bỏ ngay lập tức."""
    chunk_id = uuid.uuid4()
    real_content = "Hệ thống RAG đảm bảo trích dẫn chính xác từ tài liệu học liệu."
    chunk_mock = DocumentChunk(
        id=chunk_id,
        document_id=uuid.uuid4(),
        chunk_index=0,
        content=real_content,
        token_count=15,
        char_start=0,
        char_end=len(real_content),
        content_sha256="sha",
        vector_id=str(uuid.uuid4()),
        embedding_model="model",
        embedding_dimension=768,
    )
    context_map = {chunk_id: chunk_mock}

    # Valid quote
    valid_q = GeneratedQuestion(
        question_type="TRUE_FALSE",
        ability_level="trung_binh",
        bloom_level="Remember",
        stem="Hệ thống RAG đảm bảo trích dẫn chính xác?",
        options=[],
        answer_text="TRUE",
        explanation="Căn cứ tài liệu",
        sources=[
            QuestionSourceItem(
                chunk_id=chunk_id,
                evidence_quote="Hệ thống RAG đảm bảo",
                evidence_start=0,
                evidence_end=20,
            )
        ],
    )
    is_valid, reason = evidence_verifier.verify_evidence_quote(valid_q, context_map)
    assert is_valid is True
    assert reason is None

    # Mismatched / Hallucinated quote
    hallucinated_q = GeneratedQuestion(
        question_type="TRUE_FALSE",
        ability_level="trung_binh",
        bloom_level="Remember",
        stem="Hệ thống sử dụng LLM từ nguồn ngoài?",
        options=[],
        answer_text="TRUE",
        explanation="Căn cứ tài liệu",
        sources=[
            QuestionSourceItem(
                chunk_id=chunk_id,
                evidence_quote="Nội dung bịa đặt không có trong văn bản",
                evidence_start=0,
                evidence_end=20,
            )
        ],
    )
    is_valid, reason = evidence_verifier.verify_evidence_quote(hallucinated_q, context_map)
    assert is_valid is False
    assert "không khớp chính xác từng ký tự" in reason


@pytest.mark.asyncio
async def test_generation_job_lifecycle_and_idempotency(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession, monkeypatch):
    """AC P4-T2 & P4-T3: Tạo job sinh đề, polling SUCCEEDED, lưu batch vào PostgreSQL, kiểm tra Idempotency."""
    # Active teacher login
    login_resp = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherSecret123"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/v1/auth/change-password", headers=headers, json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"})
    new_login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"})
    auth_headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Upload and ready a document
    doc_text = (
        "Kiến trúc phần mềm phân tầng giúp tách biệt trách nhiệm giữa giao diện và nghiệp vụ.\n"
        "Cơ sở dữ liệu quan hệ PostgreSQL đóng vai trò Single Source of Truth duy nhất.\n"
        "ChromaDB hỗ trợ tìm kiếm ngữ nghĩa theo độ tương đồng Cosine 768 chiều.\n"
    ) * 4
    files = {"file": ("doc_for_job.txt", io.BytesIO(doc_text.encode("utf-8")), "text/plain")}
    up_resp = await client.post("/api/v1/documents/upload", headers=auth_headers, files=files)
    doc_id = uuid.UUID(up_resp.json()["document_id"])

    # Ingest document to READY
    await run_ingestion_pipeline(doc_id, create_test_teacher.id, db=db_session)

    # Use mock generator during unit/integration tests for deterministic behavior
    llm_generator.use_mock = True
    async def no_semantic_duplicates(_self, questions, _existing_stems):
        return [False] * len(questions)
    monkeypatch.setattr(type(evidence_verifier), "check_duplicate_questions", no_semantic_duplicates)
    try:
        # 1. Create generation job
        idempotency_key = "idem-test-key-001"
        job_payload = {
            "document_id": str(doc_id),
            "question_count": 4,
            "ability_distribution": {"trung_binh": 50, "kha": 50, "gioi": 0},
            "question_types": ["MCQ", "TRUE_FALSE"],
            "language": "vi",
        }
        create_headers = {**auth_headers, "Idempotency-Key": idempotency_key}

        create_resp = await client.post("/api/v1/generation-jobs", headers=create_headers, json=job_payload)
        assert create_resp.status_code == 202
        job_id = uuid.UUID(create_resp.json()["job_id"])
        assert create_resp.json()["status"] == "QUEUED"
        assert "Location" in create_resp.headers

        # 2. Idempotency test: Same key & same payload -> returns 202 (active) or 200 (terminal)
        dup_resp = await client.post("/api/v1/generation-jobs", headers=create_headers, json=job_payload)
        assert dup_resp.status_code in [200, 202]
        assert dup_resp.json()["job_id"] == str(job_id)

        # 3. Idempotency test: Same key & DIFFERENT payload -> 409 IDEMPOTENCY_CONFLICT
        diff_payload = {**job_payload, "question_count": 10}
        conflict_resp = await client.post("/api/v1/generation-jobs", headers=create_headers, json=diff_payload)
        assert conflict_resp.status_code == 409
        assert conflict_resp.json()["code"] == "IDEMPOTENCY_CONFLICT"

        # 4. Execute the generation job
        await execute_generation_job(job_id, create_test_teacher.id)

        # 5. Check job status via GET API
        poll_resp = await client.get(f"/api/v1/generation-jobs/{job_id}", headers=auth_headers)
        assert poll_resp.status_code == 200
        job_data = poll_resp.json()
        assert job_data["status"] == "SUCCEEDED"
        assert job_data["valid_count"] == 4
        assert job_data["exam_id"] is not None

        # Verify Exam in DB
        exam_id = uuid.UUID(job_data["exam_id"])
        exam_resp = await client.get(f"/api/v1/exams/{exam_id}", headers=auth_headers)
        assert exam_resp.status_code == 200
        exam_detail = exam_resp.json()
        assert exam_detail["review_status"] == "DRAFT"
        assert len(exam_detail["questions"]) == 4

        # Verify answers and sources are present in detailed GET for teacher review
        for q in exam_detail["questions"]:
            assert len(q["sources"]) >= 1
            assert q["sources"][0]["evidence_quote"] != ""

        # Soft-deleting the source removes it from active documents but preserves
        # the historical evidence attached to this draft exam.
        source_quote = exam_detail["questions"][0]["sources"][0]["evidence_quote"]
        delete_response = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert delete_response.status_code == 204
        hidden_document = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert hidden_document.status_code == 404
        preserved_exam = await client.get(f"/api/v1/exams/{exam_id}", headers=auth_headers)
        assert preserved_exam.status_code == 200
        assert preserved_exam.json()["questions"][0]["sources"][0]["evidence_quote"] == source_quote
    finally:
        llm_generator.use_mock = False


@pytest.mark.asyncio
async def test_backend_restart_reconciliation(clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC P4-T2: Khi backend restart, job RUNNING chưa xong được chuyển FAILED/PARTIAL_FAILED với PROCESS_INTERRUPTED."""
    doc_id = uuid.uuid4()
    doc = Document(
        id=doc_id,
        owner_id=create_test_teacher.id,
        title="Doc restart",
        file_type="txt",
        file_path="/tmp/f.txt",
        file_size_bytes=10,
        content_sha256="sha_restart",
        status="READY",
    )
    db_session.add(doc)
    await db_session.flush()

    job_id = uuid.uuid4()
    job_interrupted = GenerationJob(
        id=job_id,
        owner_id=create_test_teacher.id,
        document_id=doc_id,
        idempotency_key="restart-job-key",
        status="RUNNING",
        progress_percent=50,
        requested_count=10,
        valid_count=3,
        failed_count=0,
        provider_model="model",
        request_config={"question_count": 10, "document_id": str(doc_id)},
        request_hash="hash",
    )
    db_session.add(job_interrupted)
    await db_session.commit()

    # Trigger restart reconciliation
    await reconcile_interrupted_jobs_on_startup()

    # Expire all cached instances in db_session so fresh state is loaded from DB
    db_session.expire_all()
    stmt = select(GenerationJob).where(GenerationJob.id == job_id)
    res = await db_session.execute(stmt)
    reconciled = res.scalar_one()

    assert reconciled.status == "PARTIAL_FAILED"
    assert reconciled.error_code == "PROCESS_INTERRUPTED"
    assert reconciled.completed_at is not None


@pytest.mark.asyncio
async def test_exam_review_flow_and_optimistic_concurrency(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC P5-T1: Optimistic concurrency 409; sửa đề hạ về DRAFT; chỉ REVIEWED khi xác nhận."""
    # Active teacher login
    login_resp = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherSecret123"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/v1/auth/change-password", headers=headers, json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"})
    new_login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"})
    auth_headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Create dummy exam with question and source
    exam_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    # Create document
    doc = Document(id=doc_id, owner_id=create_test_teacher.id, title="Doc", file_type="txt", file_path="/tmp/f.txt", file_size_bytes=10, content_sha256="sha", status="READY")
    db_session.add(doc)
    await db_session.flush()

    chunk_id = uuid.uuid4()
    chunk = DocumentChunk(id=chunk_id, document_id=doc_id, chunk_index=0, content="Content text", token_count=5, char_start=0, char_end=12, content_sha256="csha", vector_id=str(uuid.uuid4()), embedding_model="m", embedding_dimension=768)
    db_session.add(chunk)
    await db_session.flush()

    exam = Exam(id=exam_id, owner_id=create_test_teacher.id, document_id=doc_id, title="Đề thi thử nghiệm", total_questions=1, ability_distribution={"trung_binh": 100, "kha": 0, "gioi": 0}, review_status="DRAFT")
    db_session.add(exam)
    await db_session.flush()

    q_id = uuid.uuid4()
    question = Question(id=q_id, exam_id=exam_id, question_type="MCQ", ability_level="trung_binh", bloom_level="Remember", stem="Nội dung câu 1?", order_index=1)
    db_session.add(question)
    await db_session.flush()

    ans = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Đáp án đúng", is_correct=True, option_order=1)
    src = QuestionSource(question_id=q_id, chunk_id=chunk_id, evidence_start=0, evidence_end=12, evidence_quote="Content text")
    db_session.add_all([ans, src])
    await db_session.commit()

    # 1. Export in DRAFT status -> MUST FAIL with 409 EXAM_NOT_REVIEWED
    draft_export_resp = await client.get(f"/api/v1/exams/{exam_id}/export?format=docx", headers=auth_headers)
    assert draft_export_resp.status_code == 409
    assert draft_export_resp.json()["code"] == "EXAM_NOT_REVIEWED"

    # 2. Get current updated_at
    exam_detail = (await client.get(f"/api/v1/exams/{exam_id}", headers=auth_headers)).json()
    curr_updated_at = exam_detail["updated_at"]

    # 3. Review exam with mismatched updated_at -> 409 Conflict
    stale_review_resp = await client.post(
        f"/api/v1/exams/{exam_id}/review",
        headers=auth_headers,
        json={"expected_updated_at": "2020-01-01T00:00:00Z"},
    )
    assert stale_review_resp.status_code == 409
    assert stale_review_resp.json()["code"] == "OPTIMISTIC_CONCURRENCY_CONFLICT"

    # 4. Review exam with matching updated_at -> 200 REVIEWED
    review_resp = await client.post(
        f"/api/v1/exams/{exam_id}/review",
        headers=auth_headers,
        json={"expected_updated_at": curr_updated_at},
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["review_status"] == "REVIEWED"

    # 5. Editing an already REVIEWED exam automatically downgrades it back to DRAFT!
    reviewed_exam_detail = (await client.get(f"/api/v1/exams/{exam_id}", headers=auth_headers)).json()
    edit_resp = await client.put(
        f"/api/v1/exams/{exam_id}",
        headers=auth_headers,
        json={
            "expected_updated_at": reviewed_exam_detail["updated_at"],
            "title": "Đề thi đã cập nhật tiêu đề mới",
        },
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["title"] == "Đề thi đã cập nhật tiêu đề mới"
    assert edit_resp.json()["review_status"] == "DRAFT"  # Returned to DRAFT


@pytest.mark.asyncio
async def test_export_engine_docx_and_pdf(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC P5-T2: Xuất file DOCX/PDF sau REVIEWED; file chỉ chứa đề thi, không lộ đáp án/lời giải/rubric/nguồn."""
    # Active teacher login
    login_resp = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherSecret123"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/v1/auth/change-password", headers=headers, json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"})
    new_login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"})
    auth_headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Setup reviewed exam
    exam_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    doc = Document(id=doc_id, owner_id=create_test_teacher.id, title="Doc", file_type="txt", file_path="/tmp/f.txt", file_size_bytes=10, content_sha256="sha", status="READY")
    chunk_id = uuid.uuid4()
    chunk = DocumentChunk(id=chunk_id, document_id=doc_id, chunk_index=0, content="Content text", token_count=5, char_start=0, char_end=12, content_sha256="csha", vector_id=str(uuid.uuid4()), embedding_model="m", embedding_dimension=768)
    exam = Exam(id=exam_id, owner_id=create_test_teacher.id, document_id=doc_id, title="Kỳ Thi Kết Thúc Học Phần", total_questions=1, ability_distribution={"trung_binh": 100, "kha": 0, "gioi": 0}, review_status="REVIEWED")
    q_id = uuid.uuid4()
    q = Question(id=q_id, exam_id=exam_id, question_type="MCQ", ability_level="trung_binh", bloom_level="Remember", stem="Khái niệm nào sau đây là cốt lõi trong phần mềm?", order_index=1)
    ans1 = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Tính toàn vẹn dữ liệu bí mật", is_correct=True, option_order=1, explanation="LỜI_GIẢI_BÍ_MẬT_KHÔNG_ĐƯỢC_LỘ")
    ans2 = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Phương án B sai", is_correct=False, option_order=2)
    ans3 = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Phương án C sai", is_correct=False, option_order=3)
    ans4 = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Phương án D sai", is_correct=False, option_order=4)
    src = QuestionSource(question_id=q_id, chunk_id=chunk_id, evidence_start=0, evidence_end=12, evidence_quote="NGUỒN_TRÍCH_DẪN_BÍ_MẬT")

    db_session.add_all([doc, chunk, exam, q, ans1, ans2, ans3, ans4, src])
    await db_session.commit()

    # 1. Export DOCX
    docx_resp = await client.get(f"/api/v1/exams/{exam_id}/export?format=docx", headers=auth_headers)
    assert docx_resp.status_code == 200
    assert "wordprocessingml" in docx_resp.headers["content-type"]
    docx_bytes = docx_resp.content
    assert len(docx_bytes) > 0

    # Read DOCX with python-docx and check text: stem & options present; explanation/rubric/source ABSENT!
    import docx as pydocx
    doc_obj = pydocx.Document(io.BytesIO(docx_bytes))
    full_doc_text = "\n".join([p.text for p in doc_obj.paragraphs])
    assert "Khái niệm nào sau đây là cốt lõi trong phần mềm?" in full_doc_text
    assert "Tính toàn vẹn dữ liệu bí mật" in full_doc_text
    assert "LỜI_GIẢI_BÍ_MẬT_KHÔNG_ĐƯỢC_LỘ" not in full_doc_text
    assert "NGUỒN_TRÍCH_DẪN_BÍ_MẬT" not in full_doc_text

    # 2. Export PDF
    pdf_resp = await client.get(f"/api/v1/exams/{exam_id}/export?format=pdf", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # 3. Export invalid format -> 422
    invalid_fmt_resp = await client.get(f"/api/v1/exams/{exam_id}/export?format=json", headers=auth_headers)
    assert invalid_fmt_resp.status_code == 422


@pytest.mark.asyncio
async def test_copy_exam_cloning(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    """AC P5-T1: Sao chép đề thi tạo bản sao độc lập ở DRAFT, giữ nguyên liên kết nguồn, không gọi LLM."""
    login_resp = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherSecret123"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await client.post("/api/v1/auth/change-password", headers=headers, json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"})
    new_login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"})
    auth_headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Create original exam
    exam_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    doc = Document(id=doc_id, owner_id=create_test_teacher.id, title="Doc", file_type="txt", file_path="/tmp/f.txt", file_size_bytes=10, content_sha256="sha", status="READY")
    chunk_id = uuid.uuid4()
    chunk = DocumentChunk(id=chunk_id, document_id=doc_id, chunk_index=0, content="Content text", token_count=5, char_start=0, char_end=12, content_sha256="csha", vector_id=str(uuid.uuid4()), embedding_model="m", embedding_dimension=768)
    exam = Exam(id=exam_id, owner_id=create_test_teacher.id, document_id=doc_id, title="Đề Thi Gốc", total_questions=1, ability_distribution={"trung_binh": 100, "kha": 0, "gioi": 0}, review_status="REVIEWED")
    q_id = uuid.uuid4()
    q = Question(id=q_id, exam_id=exam_id, question_type="MCQ", ability_level="trung_binh", bloom_level="Remember", stem="Câu hỏi gốc?", order_index=1)
    ans = Answer(id=uuid.uuid4(), question_id=q_id, answer_text="Đáp án gốc", is_correct=True, option_order=1)
    src = QuestionSource(question_id=q_id, chunk_id=chunk_id, evidence_start=0, evidence_end=12, evidence_quote="Content text")
    db_session.add_all([doc, chunk, exam, q, ans, src])
    await db_session.commit()

    # Call copy API
    copy_resp = await client.post(f"/api/v1/exams/{exam_id}/copy", headers=auth_headers)
    assert copy_resp.status_code == 201
    cloned_data = copy_resp.json()
    assert cloned_data["title"] == "Bản sao của Đề Thi Gốc"
    assert cloned_data["review_status"] == "DRAFT"
    assert cloned_data["id"] != str(exam_id)

    # Check cloned exam questions
    cloned_detail_resp = await client.get(f"/api/v1/exams/{cloned_data['id']}", headers=auth_headers)
    assert cloned_detail_resp.status_code == 200
    cloned_detail = cloned_detail_resp.json()
    assert len(cloned_detail["questions"]) == 1
    assert cloned_detail["questions"][0]["stem"] == "Câu hỏi gốc?"
    assert len(cloned_detail["questions"][0]["sources"]) == 1
