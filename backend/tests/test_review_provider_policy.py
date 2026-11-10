"""Pin the judge independently of generation and attribute judge failures correctly."""
import importlib
import json
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import settings
from app.services import generation_fallback as fallback, semantic_verifier as review
from app.services.llm_generator import GenerationError, LLMGenerator
from test_generation_semantic_gate import (
    chunk, generation_slot_ids, is_review, mcq, provider_response, review_data, slot, verdict,
)


@pytest.fixture(autouse=True)
def pinned_settings(monkeypatch):
    monkeypatch.setitem(settings.__dict__, "GENERATION_REVIEW_PROVIDER", "ninerouter")
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", True)
    monkeypatch.setattr(settings, "NINEROUTER_FALLBACK_ENABLED", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-groq-secret")
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "unit-router-secret")
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    for name in ("GEMINI", "GROQ", "NINEROUTER"):
        monkeypatch.setattr(settings, name + "_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(review.tiktoken, "get_encoding", lambda _: SimpleNamespace(
        encode=lambda value, **_: list(range(len(value) // 4))))


def install_transport(monkeypatch, *, status=200, error=None, daily=False, retain_peer=False):
    calls, review_count = [], 0
    class Client:
        def __init__(self, **_):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_):
            return False
        async def post(self, url, *, json, headers):
            nonlocal review_count
            purpose = "review" if is_review(json) else "generation"
            calls.append({"url": url, "purpose": purpose, "payload": json})
            if purpose == "generation":
                return provider_response(json, {"questions": [mcq(index) for index in generation_slot_ids(json)]})
            review_count += 1
            if retain_peer and review_count == 1:
                return provider_response(json, {"verdicts": [verdict()]})
            if error:
                raise error
            if status != 200:
                return httpx.Response(status, json={"error": {"message": "daily quota" if daily else "PRIVATE_PROVIDER_TEXT"}})
            return provider_response(json, {"verdicts": [verdict(item["candidate_id"])
                for item in review_data(json)["candidates"]]})
    monkeypatch.setattr(review.httpx, "AsyncClient", Client)
    return calls


def test_review_provider_default_remains_producer_compatible():
    assert type(settings).model_fields["GENERATION_REVIEW_PROVIDER"].default == "same"


@pytest.mark.asyncio
async def test_gemini_generation_keeps_configured_claude_judge_and_its_own_model(monkeypatch):
    calls = install_transport(monkeypatch)
    generator = LLMGenerator(api_key="unit-gemini-secret")
    output = await generator.generate_questions([slot()], [chunk()])
    assert len(output.questions) == 1
    assert "generativelanguage.googleapis.com" in calls[0]["url"]
    assert calls[1]["url"] == fallback.NINEROUTER_URL
    assert calls[1]["payload"]["model"] == settings.NINEROUTER_GENERATION_MODEL
    assert generator.last_provider_events[1]["provider"] == "ninerouter"
    assert generator.last_provider_events[1]["purpose"] == "semantic_review"


@pytest.mark.asyncio
@pytest.mark.parametrize("status, daily, error, expected", [
    (429, False, None, "SEMANTIC_REVIEW_RATE_LIMIT"),
    (429, True, None, "SEMANTIC_REVIEW_QUOTA_EXHAUSTED"),
    (503, False, None, "SEMANTIC_REVIEW_PROVIDER_ERROR"),
    (401, False, None, "SEMANTIC_REVIEW_UNAVAILABLE"),
    (200, False, httpx.ConnectError("PRIVATE_TRANSPORT_TEXT"), "SEMANTIC_REVIEW_UNAVAILABLE"),
])
async def test_judge_failure_never_cools_down_or_fails_over_the_generation_provider(
    monkeypatch, status, daily, error, expected,
):
    calls = install_transport(monkeypatch, status=status, daily=daily, error=error)
    generator = LLMGenerator(api_key="unit-gemini-secret")
    with pytest.raises(GenerationError) as caught:
        await generator.generate_questions([slot()], [chunk()])
    assert caught.value.code == expected
    assert [call["purpose"] for call in calls] == ["generation", "review"]
    assert calls[1]["url"] == fallback.NINEROUTER_URL
    assert fallback.COOLDOWNS == {}
    assert "PRIVATE_" not in json.dumps(generator.last_provider_events)


@pytest.mark.asyncio
async def test_review_budget_failure_is_not_misattributed_to_the_producer(monkeypatch):
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 1)
    calls = install_transport(monkeypatch)
    generator = LLMGenerator(api_key="unit-gemini-secret")
    with pytest.raises(GenerationError) as caught:
        await generator.generate_questions([slot()], [chunk()])
    assert caught.value.code == "SEMANTIC_REVIEW_BUDGET_TOO_LARGE"
    assert [call["purpose"] for call in calls] == ["generation"]
    assert fallback.COOLDOWNS == {}


@pytest.mark.asyncio
async def test_missing_pinned_judge_key_does_not_use_the_producers_key(monkeypatch):
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "")
    calls = install_transport(monkeypatch)
    generator = LLMGenerator(api_key="unit-gemini-secret")
    with pytest.raises(GenerationError) as caught:
        await generator.generate_questions([slot()], [chunk()])
    assert caught.value.code == "SEMANTIC_REVIEW_UNAVAILABLE"
    assert [call["purpose"] for call in calls] == ["generation"]
    assert fallback.COOLDOWNS == {}


@pytest.mark.asyncio
async def test_judge_outage_preserves_previously_reviewed_peer_and_stops_safely(monkeypatch):
    calls = install_transport(monkeypatch, status=429, retain_peer=True)
    generator = LLMGenerator(api_key="unit-gemini-secret")
    output = await generator.generate_questions([slot(), slot(2)], [chunk()])
    assert [question.slot_index for question in output.questions] == [1]
    assert generator.last_stop_error.code == "SEMANTIC_REVIEW_RATE_LIMIT"
    assert [call["purpose"] for call in calls] == ["generation", "review", "generation", "review"]
    assert all(call["url"] == fallback.NINEROUTER_URL for call in calls if call["purpose"] == "review")
    assert fallback.COOLDOWNS == {}


@pytest.mark.asyncio
async def test_worker_stops_without_a_supplemental_generation_after_a_judge_service_failure(
    monkeypatch, clean_tables, create_test_teacher, db_session,
):
    from app.models import Document, GenerationJob
    from app.services.chroma import RetrievedCandidate
    runner = importlib.import_module("app.services.job_runner")
    document = Document(id=uuid.uuid4(), owner_id=create_test_teacher.id, title="Pinned judge QA",
        file_type="txt", file_path="synthetic", file_size_bytes=200,
        content_sha256=uuid.uuid4().hex, status="READY")
    source = chunk()
    source.document_id = document.id
    config = {"document_id": str(document.id), "question_count": 1,
              "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0}, "question_types": ["MCQ"]}
    job = GenerationJob(id=uuid.uuid4(), owner_id=create_test_teacher.id, document_id=document.id,
        idempotency_key=str(uuid.uuid4()), requested_count=1, provider_model="unit",
        request_config=config, request_hash=runner.compute_request_hash(config))
    db_session.add(document)
    await db_session.flush()
    db_session.add_all([source, job])
    await db_session.commit()
    async def retrieve(**_):
        return [RetrievedCandidate(source.id, 0, source.content, .95, {})]
    monkeypatch.setattr(runner.broad_retriever, "retrieve_broad_context", retrieve)
    class UnavailableJudge(LLMGenerator):
        def __init__(self):
            super().__init__(use_mock=True)
            self.calls = 0
        async def generate_questions(self, **_):
            self.calls += 1
            raise GenerationError("SEMANTIC_REVIEW_PROVIDER_ERROR", "Controlled judge failure")
    generator = UnavailableJudge()
    await runner.execute_generation_job(job.id, create_test_teacher.id, generator)
    await db_session.refresh(job)
    assert generator.calls == 1
    assert job.status == "FAILED" and job.valid_count == 0
    assert job.error_code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
