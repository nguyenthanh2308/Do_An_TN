"""Partial-job finalization must not collide with unique question ordering."""
import importlib
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.exam import Exam
from app.models.job import GenerationJob
from app.models.question import Question
from app.schemas.question import BatchGenerationOutput, GeneratedQuestion
from app.services.chroma import RetrievedCandidate
from app.services.llm_generator import LLMGenerator
from app.services.verifier import EvidenceVerifier

runner = importlib.import_module("app.services.job_runner")


@pytest.mark.asyncio
@pytest.mark.parametrize("force_finalize_error", [False, True])
@pytest.mark.parametrize("requested_count", [4, 5])
@pytest.mark.parametrize("provider,expected_calls", [("gemini", 4), ("apivn", 8)])
async def test_partial_job_closes_and_compacts_order_without_uuid_sort_collision(
    monkeypatch, clean_tables, create_test_teacher, db_session, force_finalize_error, requested_count,
    provider, expected_calls,
):
    from app.core.config import settings
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", provider)
    document = Document(
        id=uuid.uuid4(), owner_id=create_test_teacher.id, title="Finalization QA",
        file_type="txt", file_path="synthetic", file_size_bytes=300,
        content_sha256=str(uuid.uuid4()), status="READY",
    )
    contents = [
        "Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ.",
        "Sao lưu định kỳ giúp khôi phục dữ liệu quan trọng khi thiết bị lưu trữ bị hỏng.",
    ]
    chunks = [DocumentChunk(
        id=uuid.uuid4(), document_id=document.id, chunk_index=index,
        content=content, token_count=30, char_start=index * 100, char_end=index * 100 + len(content),
        content_sha256=str(uuid.uuid4()), vector_id=str(uuid.uuid4()),
        embedding_model="test-embedding", embedding_dimension=768,
    ) for index, content in enumerate(contents)]
    config = {"document_id": str(document.id), "question_count": requested_count,
              "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0},
              "question_types": ["MCQ"]}
    job = GenerationJob(
        id=uuid.uuid4(), owner_id=create_test_teacher.id, document_id=document.id,
        idempotency_key=str(uuid.uuid4()), requested_count=requested_count, provider_model="mock",
        request_config=config, request_hash=runner.compute_request_hash(config),
    )
    db_session.add(document)
    await db_session.flush()
    db_session.add_all(chunks)
    db_session.add(job)
    await db_session.commit()

    async def retrieve(**_):
        return [RetrievedCandidate(chunk.id, index, chunk.content, 0.92, {})
                for index, chunk in enumerate(chunks)]

    monkeypatch.setattr(runner.broad_retriever, "retrieve_broad_context", retrieve)

    class PartialGenerator(LLMGenerator):
        def __init__(self):
            super().__init__(use_mock=True)
            self.calls = 0
            self.batches = []
            self.initial_failed_quote = None
            self.replan_quotes = []

        def plan_source_focus(self, slots, context_chunks, used_quotes=None):
            focused = super().plan_source_focus(slots, context_chunks, used_quotes)
            if used_quotes is None:
                catalog = self._build_evidence_catalog(context_chunks)
                first = next(slot for slot in focused if slot["slot_index"] == 1)
                self.initial_failed_quote = catalog[first["preferred_evidence_ids"][0]]["evidence_quote"]
            else:
                self.replan_quotes.append(list(used_quotes))
            return focused

        async def generate_questions(self, slots, context_chunks, language="vi", **_):
            self.calls += 1
            self.batches.append([slot["slot_index"] for slot in slots])
            if self.calls > 1:
                return BatchGenerationOutput(questions=[])
            questions = []
            for slot_index, chunk, stem, correct in [
                (2, chunks[0], "Vai trò định danh cơ bản của khóa chính là gì?", "Định danh duy nhất một hàng"),
                (3, chunks[1], "Sao lưu định kỳ giúp giải quyết sự cố hỏng thiết bị như thế nào?", "Khôi phục dữ liệu quan trọng"),
            ]:
                questions.append(GeneratedQuestion.model_validate({
                    "slot_index": slot_index, "question_type": "MCQ", "ability_level": "trung_binh",
                    "bloom_level": "Remember", "stem": stem,
                    "options": [{"text": correct, "is_correct": True},
                                {"text": "Tăng tốc mọi truy vấn", "is_correct": False},
                                {"text": "Mã hóa toàn bộ ổ đĩa", "is_correct": False},
                                {"text": "Xóa mọi dữ liệu cũ", "is_correct": False}],
                    "answer_text": correct, "explanation": "Đáp án được hỗ trợ bởi câu nguồn tương ứng.",
                    "rubric": [], "sources": [{"chunk_id": chunk.id, "evidence_quote": chunk.content,
                                                "evidence_start": 0, "evidence_end": len(chunk.content)}],
                }))
            return BatchGenerationOutput(questions=questions)

    class NoDuplicates(EvidenceVerifier):
        async def check_duplicate_questions(self, questions, *_args, **_kwargs):
            return [False] * len(questions)

    # SQLAlchemy flushes updates by PK. Force old position 3 to sort before 2:
    # a direct 3->2 update then collides with the still-existing position 2.
    exam_id = uuid.UUID("80000000-0000-0000-0000-000000000001")
    question_2_id = uuid.UUID("ffffffff-ffff-ffff-ffff-fffffffffffe")
    question_3_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    original_uuid4 = uuid.uuid4
    planned_ids = iter([exam_id, question_2_id, question_3_id])

    def ordered_uuid4():
        try:
            return next(planned_ids)
        except StopIteration:
            return original_uuid4()

    monkeypatch.setattr(runner.uuid, "uuid4", ordered_uuid4)
    if force_finalize_error:
        async def fail_finalize(*_args, **_kwargs):
            raise RuntimeError("Controlled QA finalization failure")
        monkeypatch.setattr(runner, "_compact_question_order", fail_finalize)
    generator = PartialGenerator()
    try:
        await runner.execute_generation_job(job.id, create_test_teacher.id, generator, NoDuplicates())
    except IntegrityError:
        pytest.fail("IntegrityError: final renumbering collided with uq_questions_exam_order", pytrace=False)
    await db_session.refresh(job)
    assert job.status == "PARTIAL_FAILED"
    assert (job.valid_count, job.failed_count, job.progress_percent) == (2, requested_count - 2, 100)
    assert job.error_code == ("GENERATION_INTERNAL_ERROR" if force_finalize_error else "PARTIAL_RESULTS")
    if not force_finalize_error:
        assert f"Trung bình {requested_count - 2}" in job.error_message
    assert job.completed_at is not None
    assert generator.calls == expected_calls
    assert generator.replan_quotes
    assert generator.batches[-2:] == ([[1], [4]] if requested_count == 4 else [[1, 4], [5]])
    questions = (await db_session.execute(
        select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index)
    )).scalars().all()
    expected_positions = [2, 3] if force_finalize_error else [1, 2]
    assert [(question.id, question.order_index) for question in questions] == [
        (question_2_id, expected_positions[0]), (question_3_id, expected_positions[1]),
    ]
    exam = await db_session.get(Exam, exam_id)
    assert exam.total_questions == 2 and exam.review_status == "DRAFT"
