"""Phase 7 gaps: real-provider adapter behavior and failure boundaries.

These tests never send requests to Gemini; the provider HTTP layer is fake.
"""
import importlib
import json
import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.job import GenerationJob
from app.services.job_runner import bound_batch_questions
from app.schemas.question import GeneratedQuestion, QuestionSourceItem, allocate_questions_by_matrix
from app.services.llm_generator import LLMGenerator, QuotaExhaustedError
from app.services.verifier import EvidenceVerifier

llm_module = importlib.import_module("app.services.llm_generator")


def test_batch_output_shortfall_and_overflow_are_bounded():
    kept, missing = bound_batch_questions(["question-1"], 5)
    assert kept == ["question-1"]
    assert missing == 4
    kept, missing = bound_batch_questions(["one", "two", "three"], 2)
    assert kept == ["one", "two"]
    assert missing == 0


def make_chunk() -> DocumentChunk:
    content = "Kiểm thử đơn vị kiểm tra một thành phần. Kiểm thử tích hợp kiểm tra tương tác giữa nhiều thành phần."
    return DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0,
        content=content, token_count=40, char_start=0, char_end=len(content),
        content_sha256="synthetic", vector_id=str(uuid.uuid4()),
        embedding_model="test-embedding", embedding_dimension=768,
    )


def make_question(chunk: DocumentChunk, quote: str, end: int, answer: str = "TRUE") -> GeneratedQuestion:
    return GeneratedQuestion(
        question_type="TRUE_FALSE", ability_level="trung_binh", bloom_level="Remember",
        stem="Kiểm thử đơn vị kiểm tra một thành phần?", options=[],
        answer_text=answer, explanation="Cần giảng viên xác minh nội dung.", rubric=[],
        sources=[QuestionSourceItem(
            chunk_id=chunk.id, evidence_quote=quote,
            evidence_start=0, evidence_end=end,
        )],
    )


def test_exact_quote_offset_alignment_and_hallucination_rejection():
    chunk = make_chunk()
    quote = "Kiểm thử đơn vị kiểm tra một thành phần."
    verifier = EvidenceVerifier()
    wrong_offset = make_question(chunk, quote, len(quote) + 2)
    assert verifier.verify_evidence_quote(wrong_offset, {chunk.id: chunk})[0] is False
    verifier.align_quote_offsets(wrong_offset, {chunk.id: chunk})
    assert wrong_offset.sources[0].evidence_end == len(quote)
    assert verifier.verify_evidence_quote(wrong_offset, {chunk.id: chunk}) == (True, None)

    invented = make_question(chunk, "Trích dẫn không hề có trong chunk.", 33)
    verifier.align_quote_offsets(invented, {chunk.id: chunk})
    assert verifier.verify_evidence_quote(invented, {chunk.id: chunk})[0] is False


def test_exact_evidence_does_not_prove_answer_correctness():
    chunk = make_chunk()
    quote = "Kiểm thử đơn vị kiểm tra một thành phần."
    question = make_question(chunk, quote, len(quote), answer="FALSE")
    assert EvidenceVerifier().verify_evidence_quote(question, {chunk.id: chunk}) == (True, None)
    # This is an intentionally false answer. The structural verifier must not be
    # misreported as a teacher's semantic/Bloom quality assessment.


class FakeResponse:
    def __init__(self, status: int, body: dict | None = None, *, text: str = "", headers: dict | None = None):
        self.status_code = status
        self._body = body or {}
        self.text = text
        self.headers = headers or {}

    def json(self):
        return self._body


class FakeProviderClient:
    def __init__(self, responses: list[FakeResponse], requests: list):
        self.responses = responses
        self.requests = requests

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def post(self, url, *, json, headers):
        self.requests.append((url, json, headers))
        return self.responses.pop(0)


def valid_response(generator: LLMGenerator, chunk: DocumentChunk, slots: list) -> FakeResponse:
    result = generator._generate_mock_questions(slots, [chunk]).model_dump(mode="json")
    for question in result["questions"]:
        question["sources"] = [{"evidence_id": "C1S1"}]
    return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}]})


@pytest.mark.asyncio
async def test_provider_429_obeys_retry_after_and_keeps_key_out_of_url(monkeypatch):
    generator = LLMGenerator(api_key="fake-provider-key", use_mock=False)
    chunk = make_chunk()
    slots = allocate_questions_by_matrix(1, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["TRUE_FALSE"])
    requests = []
    responses = [FakeResponse(429, text="Too many requests", headers={"Retry-After": "5"}), valid_response(generator, chunk, slots)]
    monkeypatch.setattr(llm_module.httpx, "AsyncClient", lambda **_: FakeProviderClient(responses, requests))
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", fake_sleep)
    output = await generator.generate_questions(slots, [chunk])
    assert len(output.questions) == 1
    assert len(requests) == 2
    assert waits[0] >= 5
    assert all("key=" not in request[0] for request in requests)
    assert all(request[2].get("x-goog-api-key") == "fake-provider-key" for request in requests)
    assert requests[0][1]["generationConfig"]["responseSchema"]


@pytest.mark.asyncio
async def test_provider_invalid_schema_gets_one_repair(monkeypatch):
    generator = LLMGenerator(api_key="fake-provider-key", use_mock=False)
    chunk = make_chunk()
    slots = allocate_questions_by_matrix(1, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["TRUE_FALSE"])
    requests = []
    invalid = FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": '{"questions":[{"bad":true}]}' }]}}]})
    responses = [invalid, valid_response(generator, chunk, slots)]
    monkeypatch.setattr(llm_module.httpx, "AsyncClient", lambda **_: FakeProviderClient(responses, requests))
    output = await generator.generate_questions(slots, [chunk])
    assert len(output.questions) == 1
    assert generator.last_repair_count == 1
    assert len(requests) == 2


@pytest.mark.asyncio
async def test_provider_daily_quota_does_not_switch_model(monkeypatch):
    generator = LLMGenerator(api_key="fake-provider-key", use_mock=False)
    chunk = make_chunk()
    slots = allocate_questions_by_matrix(1, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["TRUE_FALSE"])
    requests = []
    responses = [FakeResponse(429, text="RESOURCE_EXHAUSTED daily quota")]
    monkeypatch.setattr(llm_module.httpx, "AsyncClient", lambda **_: FakeProviderClient(responses, requests))
    with pytest.raises(QuotaExhaustedError):
        await generator.generate_questions(slots, [chunk])
    assert len(requests) == 1
    assert generator.model_name in requests[0][0]


@pytest.mark.asyncio
async def test_cancel_queued_and_running_jobs(client: httpx.AsyncClient, clean_tables, create_test_teacher, db_session: AsyncSession):
    first_login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherSecret123"})
    first_header = {"Authorization": f"Bearer {first_login.json()['access_token']}"}
    changed = await client.post("/api/v1/auth/change-password", headers=first_header, json={"current_password": "TeacherSecret123", "new_password": "TeacherNewSecret123"})
    assert changed.status_code == 200
    login = await client.post("/api/v1/auth/login", json={"email": "test_teacher@example.com", "password": "TeacherNewSecret123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    doc = Document(
        id=uuid.uuid4(), owner_id=create_test_teacher.id, title="Document cancel QA",
        file_type="txt", file_path="synthetic-only", file_size_bytes=100,
        content_sha256="cancel-phase7", status="READY",
    )
    db_session.add(doc)
    await db_session.flush()
    jobs = []
    for index, state in enumerate(("QUEUED", "RUNNING")):
        job = GenerationJob(
            id=uuid.uuid4(), owner_id=create_test_teacher.id, document_id=doc.id,
            idempotency_key=f"phase7-cancel-{index}", status=state,
            requested_count=1, valid_count=0, failed_count=0, progress_percent=0,
            provider_model="mock", request_config={"document_id": str(doc.id)},
            request_hash=f"cancel-hash-{index}",
        )
        jobs.append(job)
        db_session.add(job)
    await db_session.commit()
    queued = await client.post(f"/api/v1/generation-jobs/{jobs[0].id}/cancel", headers=headers)
    running = await client.post(f"/api/v1/generation-jobs/{jobs[1].id}/cancel", headers=headers)
    assert (queued.status_code, queued.json()["status"]) == (200, "CANCELLED")
    assert (running.status_code, running.json()["status"]) == (202, "CANCELLING")
