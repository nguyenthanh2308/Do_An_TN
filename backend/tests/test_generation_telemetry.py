"""Telemetry stores measured metadata, never provider payloads or credentials."""

from types import SimpleNamespace
from datetime import datetime, timezone
import importlib
import uuid

import httpx
import pytest

from app.core.config import settings
from app.models.document import Document
from app.models.job import GenerationJob
from app.services import generation_fallback as fallback
from app.services.llm_generator import LLMGenerator
from test_generation_reliability import sample_chunk, slots_for

llm_module = importlib.import_module("app.services.llm_generator")

from app.services.generation_fallback import record_response
from app.services.job_runner import _save_checkpoint, compute_request_hash, summarize_provider_timings


def test_provider_timing_summary_separates_generation_and_review():
    events = [
        {"purpose": "generation", "request_latency_ms": 200, "quota_wait_ms": 30,
         "prompt_build_ms": 4.5, "validation_ms": 6, "parsed_candidate_count": 3},
        {"purpose": "semantic_review", "request_latency_ms": 100, "quota_wait_ms": 10,
         "prompt_build_ms": 2.5, "validation_ms": 5, "accepted_count": 2},
        {"purpose": "semantic_review", "request_latency_ms": -1, "quota_wait_ms": "bad"},
    ]
    assert summarize_provider_timings(events) == {
        "provider_generation_request": 200, "provider_review_request": 100,
        "quota_wait": 40, "generation_prompt_build": 4.5,
        "review_prompt_build": 2.5, "generation_validation": 6,
        "review_validation": 5,
    }


def test_response_event_uses_allowlisted_metrics_only():
    generator = SimpleNamespace(last_provider_events=[])
    response = SimpleNamespace(
        status_code=200, headers={},
        json=lambda: {"usage": {"prompt_tokens": 12, "completion_tokens": 4,
                                "total_tokens": 16},
                      "messages": [{"content": "PRIVATE_STUDY_TEXT"}],
                      "secret": "PRIVATE_API_KEY"},
    )
    record_response(generator, "ninerouter", "kr/claude-sonnet-4.5", response,
                    [{"slot_index": 2}], request_latency_ms=100, quota_wait_ms=10)
    event = generator.last_provider_events[0]
    assert event == {"provider": "ninerouter", "model": "kr/claude-sonnet-4.5", "purpose": "generation",
                     "http_status": 200, "slot_indices": [2],
                     "request_latency_ms": 100, "quota_wait_ms": 10,
                     "prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16}


@pytest.mark.asyncio
async def test_cancelled_checkpoint_keeps_prior_progress_and_terminal_time(
    clean_tables, create_test_teacher, db_session,
):
    document = Document(id=uuid.uuid4(), owner_id=create_test_teacher.id,
                        title="Telemetry QA", file_type="txt", file_path="synthetic",
                        file_size_bytes=100, content_sha256=uuid.uuid4().hex, status="READY")
    config = {"document_id": str(document.id), "question_count": 1,
              "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0},
              "question_types": ["MCQ"]}
    job = GenerationJob(id=uuid.uuid4(), owner_id=create_test_teacher.id,
                        document_id=document.id, idempotency_key=str(uuid.uuid4()),
                        requested_count=1, provider_model="unit", request_config=config,
                        request_hash=compute_request_hash(config),
                        checkpoint_json={"accepted_slot_indices": [1], "stage_timings_ms": {"retrieval": 7}},
                        cancel_requested_at=datetime.now(timezone.utc))
    db_session.add(document)
    await db_session.flush()
    db_session.add(job)
    await db_session.commit()
    await _save_checkpoint(job.id, uuid.uuid4(), [], {1}, {1}, 0, 0, 0, {}, {},
                           provider_events=[{"purpose": "generation", "error_code": "NETWORK_ERROR"}],
                           stage_timings_ms={"queue_wait": 3})
    await db_session.refresh(job)
    assert job.status == "CANCELLED"
    assert job.checkpoint_json["accepted_slot_indices"] == [1]
    assert job.checkpoint_json["stage_timings_ms"]["retrieval"] == 7
    assert job.checkpoint_json["stage_timings_ms"]["queue_wait"] == 3
    assert job.checkpoint_json["stage_timings_ms"]["end_to_end"] >= 0
    assert job.checkpoint_json["provider_events"][0]["error_code"] == "NETWORK_ERROR"


@pytest.mark.asyncio
async def test_ninerouter_network_failure_records_attempt_without_payload(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "ninerouter")
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "PRIVATE_TEST_KEY")
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 100000)

    class FailingClient:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, *_args, **_kwargs):
            raise httpx.ConnectError("PRIVATE_PROVIDER_ERROR")

    monkeypatch.setattr(fallback.httpx, "AsyncClient", FailingClient)
    generator = LLMGenerator(api_key="")
    with pytest.raises(Exception):
        await generator.generate_questions(slots_for(1), [sample_chunk()])
    assert generator.last_provider_call_count == 1
    assert len(generator.last_provider_events) == 1
    event = generator.last_provider_events[0]
    assert event["purpose"] == "generation" and event["error_code"] == "NETWORK_ERROR"
    assert "http_status" not in event
    assert event["request_latency_ms"] >= 0 and event["prompt_build_ms"] >= 0
    assert "PRIVATE_TEST_KEY" not in str(event) and "PRIVATE_PROVIDER_ERROR" not in str(event)


@pytest.mark.asyncio
async def test_gemini_timeout_retries_each_have_safe_attempt_event(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)

    class FailingClient:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, *_args, **_kwargs):
            raise httpx.ReadTimeout("PRIVATE_PROVIDER_ERROR")

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(llm_module.httpx, "AsyncClient", FailingClient)
    monkeypatch.setattr(llm_module.asyncio, "sleep", no_sleep)
    generator = LLMGenerator(api_key="PRIVATE_TEST_KEY")
    with pytest.raises(Exception):
        await generator.generate_questions(slots_for(1), [sample_chunk()])
    assert generator.last_provider_call_count == 4
    assert len(generator.last_provider_events) == 4
    assert all(event["error_code"] == "NETWORK_ERROR" and event["purpose"] == "generation"
               and "http_status" not in event for event in generator.last_provider_events)
    assert "PRIVATE_TEST_KEY" not in str(generator.last_provider_events)
    assert "PRIVATE_PROVIDER_ERROR" not in str(generator.last_provider_events)
