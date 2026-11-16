"""Regression cases reproduced from the real 20-question Free Tier run."""
import importlib
import json
import uuid

import pytest
from sqlalchemy import select

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.job import GenerationJob
from app.models.question import Question
from app.schemas.question import BatchGenerationOutput, allocate_questions_by_matrix
from app.services.chroma import RetrievedCandidate
from app.services.llm_generator import LLMGenerator
from app.services.verifier import EvidenceVerifier

llm_module = importlib.import_module("app.services.llm_generator")
runner_module = importlib.import_module("app.services.job_runner")


def sample_chunk(document_id=None):
    content = "Kiểm thử đơn vị xác minh một thành phần. Kiểm thử tích hợp xác minh tương tác."
    return DocumentChunk(id=uuid.uuid4(), document_id=document_id or uuid.uuid4(), chunk_index=0,
                         content=content, token_count=35, char_start=0, char_end=len(content),
                         content_sha256="reliability", vector_id=str(uuid.uuid4()),
                         embedding_model="test-embedding", embedding_dimension=768)


def slots_for(count=5):
    return allocate_questions_by_matrix(count, {"trung_binh": 100, "kha": 0, "gioi": 0},
                                        ["MCQ", "TRUE_FALSE", "FILL_BLANK", "ESSAY"])


def install_provider(monkeypatch, outputs):
    requests = []

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            requests.append(json)
            body = outputs.pop(0)

            class Response:
                status_code = body.get("_status", 200)
                headers = body.get("_headers", {})
                text = __import__("json").dumps(body)

                def json(self):
                    if self.status_code != 200:
                        return body
                    return {"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(body)}]}}]}

            return Response()

    monkeypatch.setattr(llm_module.httpx, "AsyncClient", Client)
    return requests


def raw_questions(generator, slots, chunk):
    questions = generator._generate_mock_questions(slots, [chunk]).model_dump(mode="json")["questions"]
    for slot, question in zip(slots, questions):
        question["slot_index"] = slot["slot_index"]
        question["sources"] = [{"evidence_id": key} for key in generator._build_evidence_catalog([chunk])]
    return questions


@pytest.mark.asyncio
async def test_one_invalid_fill_blank_does_not_discard_four_valid_questions(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(), sample_chunk()
    good = raw_questions(generator, slots, chunk)
    broken = [dict(question) for question in good]
    broken[2] = {**broken[2], "stem": "Điền nội dung còn thiếu: [blank]."}
    requests = install_provider(monkeypatch, [{"questions": broken}, {"questions": [good[2]]}])
    result = await generator.generate_questions(slots, [chunk])
    assert len(result.questions) == 5
    assert {question.stem for question in result.questions} == {question["stem"] for question in good}
    assert generator.last_repair_count == 1
    assert len(requests) == 2


@pytest.mark.asyncio
async def test_short_output_repairs_missing_slots_without_losing_first_question(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(), sample_chunk()
    good = raw_questions(generator, slots, chunk)
    install_provider(monkeypatch, [{"questions": good[:1]}, {"questions": good[1:]}])
    result = await generator.generate_questions(slots, [chunk])
    assert len(result.questions) == 5
    assert sorted(question.slot_index for question in result.questions) == [1, 2, 3, 4, 5]


@pytest.mark.asyncio
async def test_wrong_type_for_explicit_slot_is_not_accepted(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(1), sample_chunk()
    correct = raw_questions(generator, slots, chunk)
    wrong = raw_questions(generator, slots_for(2), chunk)[1]
    wrong["slot_index"] = 1
    install_provider(monkeypatch, [{"questions": [wrong]}, {"questions": correct}])
    result = await generator.generate_questions(slots, [chunk])
    assert result.questions[0].question_type == "MCQ"
    assert generator.last_repair_count == 1


@pytest.mark.asyncio
async def test_failed_repair_preserves_initial_valid_questions(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(), sample_chunk()
    good = raw_questions(generator, slots, chunk)
    install_provider(monkeypatch, [{"questions": good[:4]}, {"questions": [{"invalid": True}]}])
    result = await generator.generate_questions(slots, [chunk])
    assert len(result.questions) == 4
    assert generator.last_repair_count == 1


@pytest.mark.asyncio
async def test_duplicate_vectors_are_reused_only_within_verifier_instance():
    class Embeddings:
        def __init__(self):
            self.requests = []

        async def get_embeddings_batch(self, texts):
            self.requests.append(texts)
            known = {"alpha": [1., 0., 0.], "beta": [0., 1., 0.], "gamma": [0., 0., 1.]}
            return [known[text] for text in texts]

    client = Embeddings()
    verifier = EvidenceVerifier(client_ai=client)
    questions = LLMGenerator(use_mock=True)._generate_mock_questions(slots_for(3), [sample_chunk()]).questions
    for question, stem in zip(questions, ["alpha", "beta", "gamma"]):
        question.stem = stem
    assert await verifier.check_duplicate_questions(questions[:2], []) == [False, False]
    assert await verifier.check_duplicate_questions(questions[2:], ["alpha", "beta"]) == [False]
    assert [len(texts) for texts in client.requests] == [2, 1]


@pytest.mark.asyncio
async def test_failed_semantic_duplicate_check_is_not_silently_accepted():
    class BrokenEmbedding:
        async def get_embeddings_batch(self, texts):
            raise RuntimeError("provider unavailable")

    questions = LLMGenerator(use_mock=True)._generate_mock_questions(slots_for(2), [sample_chunk()]).questions
    with pytest.raises(RuntimeError, match="DUPLICATE_CHECK_FAILED"):
        await EvidenceVerifier(client_ai=BrokenEmbedding()).check_duplicate_questions(questions, [])


@pytest.mark.asyncio
async def test_minute_quota_resource_exhausted_retries_instead_of_claiming_daily_exhaustion(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(1), sample_chunk()
    good = raw_questions(generator, slots, chunk)
    install_provider(monkeypatch, [
        {"_status": 429, "error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded",
          "details": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"},
                      {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "5s"}]}},
        {"questions": good},
    ])
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", sleep)
    result = await generator.generate_questions(slots, [chunk])
    assert len(result.questions) == 1
    assert waits[0] >= 5


@pytest.mark.asyncio
async def test_quota_during_repair_preserves_already_valid_questions(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(), sample_chunk()
    good = raw_questions(generator, slots, chunk)
    install_provider(monkeypatch, [
        {"questions": good[:4]},
        {"_status": 429, "error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded",
          "details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}},
    ])
    result = await generator.generate_questions(slots, [chunk])
    assert len(result.questions) == 4
    assert generator.last_stop_error.code == "PROVIDER_QUOTA_EXHAUSTED"


@pytest.mark.asyncio
async def test_evidence_reference_uses_backend_exact_quote_and_offsets(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(1), sample_chunk()
    question = raw_questions(generator, slots, chunk)[0]
    question["sources"] = [{"evidence_id": "C1S1"}]
    install_provider(monkeypatch, [{"questions": [question]}, {"questions": [question]}])
    output = await generator.generate_questions(slots, [chunk])
    source = output.questions[0].sources[0]
    assert source.chunk_id == chunk.id
    assert source.evidence_quote == "Kiểm thử đơn vị xác minh một thành phần."
    assert chunk.content[source.evidence_start:source.evidence_end] == source.evidence_quote


@pytest.mark.asyncio
async def test_unknown_evidence_reference_is_rejected_then_repaired(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(1), sample_chunk()
    good = raw_questions(generator, slots, chunk)[0]
    good["sources"] = [{"evidence_id": "C1S1"}]
    bad = {**good, "sources": [{"evidence_id": "SOURCE_DOES_NOT_EXIST"}]}
    install_provider(monkeypatch, [{"questions": [bad]}, {"questions": [good]}])
    output = await generator.generate_questions(slots, [chunk])
    assert len(output.questions) == 1
    assert generator.last_repair_count == 1
    assert EvidenceVerifier().verify_evidence_quote(output.questions[0], {chunk.id: chunk})[0]


@pytest.mark.asyncio
async def test_gemini_rejects_catalog_reference_outside_transmitted_packet(monkeypatch):
    generator = LLMGenerator(api_key="fake-key")
    slots, chunk = slots_for(1), sample_chunk()
    slots[0]["preferred_evidence_ids"] = ["C1S1"]
    good = raw_questions(generator, slots, chunk)[0]
    good["sources"] = [{"evidence_id": "C1S1"}]
    bad = {**good, "sources": [{"evidence_id": "C1S2"}]}
    requests = install_provider(monkeypatch, [{"questions": [bad]}, {"questions": [good]}])

    output = await generator.generate_questions(slots, [chunk])

    assert len(output.questions) == 1
    assert generator.last_repair_count == 1
    for request in requests:
        prompt = request["contents"][0]["parts"][0]["text"]
        assert "Kiểm thử tích hợp xác minh tương tác." not in prompt
    assert output.questions[0].sources[0].evidence_quote == "Kiểm thử đơn vị xác minh một thành phần."


@pytest.mark.asyncio
async def test_job_refills_only_failed_slots_and_counts_unique_unfilled_slots(
    monkeypatch, clean_tables, create_test_teacher, db_session,
):
    document = Document(id=uuid.uuid4(), owner_id=create_test_teacher.id, title="Reliability QA",
                        file_type="txt", file_path="synthetic", file_size_bytes=300,
                        content_sha256=str(uuid.uuid4()), status="READY")
    chunk = sample_chunk(document.id)
    db_session.add(document)
    await db_session.flush()
    db_session.add(chunk)
    config = {"document_id": str(document.id), "question_count": 4,
              "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0},
              "question_types": ["MCQ", "TRUE_FALSE", "FILL_BLANK", "ESSAY"]}
    job = GenerationJob(id=uuid.uuid4(), owner_id=create_test_teacher.id, document_id=document.id,
                        idempotency_key=str(uuid.uuid4()), requested_count=4, provider_model="fake",
                        request_config=config, request_hash=runner_module.compute_request_hash(config))
    db_session.add(job)
    await db_session.commit()

    async def retrieve(**_):
        return [RetrievedCandidate(chunk.id, 0, chunk.content, 0.92, {})]

    monkeypatch.setattr(runner_module.broad_retriever, "retrieve_broad_context", retrieve)

    class DropOneGenerator(LLMGenerator):
        def __init__(self):
            super().__init__(use_mock=True)
            self.calls = []

        async def generate_questions(self, slots, context_chunks, language="vi", **kwargs):
            self.calls.append([slot["slot_index"] for slot in slots])
            output = self._generate_mock_questions(slots, context_chunks)
            for slot, question in zip(slots, output.questions):
                question.slot_index = slot["slot_index"]
            if len(self.calls) == 1:
                return BatchGenerationOutput(questions=output.questions[1:])
            return output

    class NoDuplicates(EvidenceVerifier):
        async def check_duplicate_questions(self, new_questions, existing_stems, **_):
            return [False] * len(new_questions)

    generator = DropOneGenerator()
    await runner_module.execute_generation_job(job.id, create_test_teacher.id, generator, NoDuplicates())
    await db_session.refresh(job)
    assert job.status == "SUCCEEDED"
    assert (job.valid_count, job.failed_count) == (4, 0)
    assert generator.calls == [[1, 2, 3, 4], [1]]
    questions = (await db_session.execute(select(Question).where(Question.exam_id.in_(
        select(runner_module.Exam.id).where(runner_module.Exam.job_id == job.id)
    )))).scalars().all()
    assert len(questions) == 4
    assert [question.order_index for question in sorted(questions, key=lambda item: item.order_index)] == [1, 2, 3, 4]
    assert sorted(questions, key=lambda item: item.order_index)[0].question_type == "MCQ"
