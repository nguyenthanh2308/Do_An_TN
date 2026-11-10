"""The existing supplemental pass must retain controlled semantic rejection reasons."""
import importlib
import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models import Document, DocumentChunk, GenerationJob, Question
from app.services import generation_fallback as fallback
from app.services import semantic_verifier
from app.services.chroma import RetrievedCandidate
from app.services.llm_generator import LLMGenerator
from app.services.verifier import EvidenceVerifier
from test_generation_semantic_gate import (
    chunk, configure_provider, generation_slot_ids, mcq, review_data, slot, transport, verdict,
)

runner = importlib.import_module("app.services.job_runner")


@pytest.fixture(autouse=True)
def controlled_provider_settings(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "ninerouter")
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", False)
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "unit-router-secret")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-groq-secret")
    monkeypatch.setattr(settings, "NINEROUTER_BATCH_SIZE", 5)
    for provider in ("NINEROUTER", "GROQ", "GEMINI"):
        monkeypatch.setattr(settings, provider + "_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(semantic_verifier.tiktoken, "get_encoding", lambda _: SimpleNamespace(
        encode=lambda value, **_: list(range(len(value) // 4))))


def generation_feedback(payload):
    if "contents" in payload:
        text = payload["contents"][0]["parts"][0]["text"]
        if "repair_feedback:\n" not in text:
            return []
        return json.loads(text.split("repair_feedback:\n", 1)[1].split("\n", 1)[0])
    data = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0])
    return data.get("repair_feedback", [])


def saved_question(index, *, wrong=False):
    raw = mcq(index, wrong=wrong)
    if index == 2:
        texts = ["Khôi phục dữ liệu quan trọng khi thiết bị lưu trữ bị hỏng",
                 "Sắp xếp dữ liệu quan trọng theo thứ tự chữ cái",
                 "Tăng tốc mọi truy vấn của cơ sở dữ liệu", "Cấp quyền cho tài khoản quản trị"]
        selected = 1 if wrong else 0
        raw.update(stem="Sao lưu định kỳ giúp khôi phục dữ liệu trong sự cố nào?",
                   options=[{"text": text, "is_correct": i == selected} for i, text in enumerate(texts)],
                   answer_text=texts[selected], sources=[{"evidence_id": "C2S1"}])
    return raw


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
@pytest.mark.parametrize("rejected_slot", [1, 2])
@pytest.mark.parametrize("extra_pass", [False, True])
async def test_supplemental_prompt_keeps_only_pending_semantic_reason_without_double_counting(
    monkeypatch, clean_tables, create_test_teacher, db_session, provider, rejected_slot, extra_pass,
):
    document = Document(id=uuid.uuid4(), owner_id=create_test_teacher.id, title="Supplemental feedback QA",
        file_type="txt", file_path="synthetic", file_size_bytes=400,
        content_sha256=uuid.uuid4().hex, status="READY")
    contents = ["Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ.",
                "Sao lưu định kỳ giúp khôi phục dữ liệu quan trọng khi thiết bị lưu trữ bị hỏng."]
    chunks = [DocumentChunk(id=uuid.uuid4(), document_id=document.id, chunk_index=index,
        content=content, token_count=30, char_start=index * 100, char_end=index * 100 + len(content),
        content_sha256=uuid.uuid4().hex, vector_id=str(uuid.uuid4()),
        embedding_model="unit", embedding_dimension=768) for index, content in enumerate(contents)]
    config = {"document_id": str(document.id), "question_count": rejected_slot,
              "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0},
              "question_types": ["MCQ"], "exam_profile": "BALANCED", "language": "vi"}
    job = GenerationJob(id=uuid.uuid4(), owner_id=create_test_teacher.id, document_id=document.id,
        idempotency_key=str(uuid.uuid4()), requested_count=rejected_slot, provider_model="unit",
        request_config=config, request_hash=runner.compute_request_hash(config))
    db_session.add(document)
    await db_session.flush()
    db_session.add_all([*chunks, job])
    await db_session.commit()

    async def retrieve(**_):
        return [RetrievedCandidate(chunk.id, index, chunk.content, .95, {}) for index, chunk in enumerate(chunks)]
    monkeypatch.setattr(runner.broad_retriever, "retrieve_broad_context", retrieve)

    class NoDuplicates(EvidenceVerifier):
        async def check_duplicate_questions(self, questions, *_args, **_kwargs):
            return [False] * len(questions)

    generation_requests = []
    def respond(purpose, payload, _call):
        if purpose == "generation":
            generation_requests.append(payload)
            feedback = generation_feedback(payload)
            repaired = any(item.get("slot_index") == rejected_slot and item.get("code") == "SEMANTIC_WRONG_ANSWER"
                           for item in feedback)
            if extra_pass and len(generation_requests) == 2:
                repaired = False
            return {"questions": [saved_question(index, wrong=index == rejected_slot and not repaired)
                                  for index in generation_slot_ids(payload)]}
        return {"verdicts": [verdict(item["candidate_id"]) for item in review_data(payload)["candidates"]]}

    generator = LLMGenerator(api_key="unit-gemini-secret")
    configure_provider(monkeypatch, generator, provider)
    calls = transport(monkeypatch, respond)
    await runner.execute_generation_job(job.id, create_test_teacher.id, generator, NoDuplicates())
    passes = 3 if extra_pass and rejected_slot == 2 else 2
    assert [generation_slot_ids(payload) for payload in generation_requests] == [
        list(range(1, rejected_slot + 1)), *([[rejected_slot]] * (passes - 1))]
    assert generation_feedback(generation_requests[0]) == []
    hints = generation_feedback(generation_requests[1])
    assert [(hint["slot_index"], hint.get("code")) for hint in hints] == [(rejected_slot, "SEMANTIC_WRONG_ANSWER")]
    assert "Independently solve" in hints[0]["instruction"]
    await db_session.refresh(job)
    if extra_pass and rejected_slot == 1:
        assert (job.status, job.valid_count, job.failed_count) == ("FAILED", 0, 1)
    else:
        assert (job.status, job.valid_count, job.failed_count) == ("SUCCEEDED", rejected_slot, 0)
    failures = 2 if extra_pass else 1
    assert job.checkpoint_json["rejection_counts"]["SEMANTIC_WRONG_ANSWER"] == failures
    assert job.checkpoint_json["rejection_by_slot"][str(rejected_slot)]["SEMANTIC_WRONG_ANSWER"] == failures
    timings = job.checkpoint_json["stage_timings_ms"]
    assert timings["queue_wait"] >= 0 and timings["end_to_end"] >= timings["queue_wait"]
    assert timings["provider_generation_request"] >= 0
    assert timings["provider_review_request"] >= 0
    assert [event["purpose"] for event in job.checkpoint_json["provider_events"]] == [
        "generation", "semantic_review"] * passes
    assert all("prompt_build_ms" in event for event in job.checkpoint_json["provider_events"])
    assert job.repair_count == 0 and job.attempt_count == 2 * passes
    assert [call["purpose"] for call in calls] == ["generation", "review"] * passes
    assert len((await db_session.execute(select(Question))).scalars().all()) == job.valid_count


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
@pytest.mark.parametrize("code, instruction", [
    ("SEMANTIC_BLOOM_MISMATCH", "requested cognitive operation"),
    ("SEMANTIC_UNSUPPORTED_ANSWER", "subject rules"),
    ("SEMANTIC_WRONG_ANSWER", "Independently solve"),
    ("SEMANTIC_AMBIGUOUS_OPTIONS", "Exactly one option"),
    ("SEMANTIC_DUPLICATE_KNOWLEDGE", "different knowledge relationship"),
])
async def test_optional_feedback_is_controlled_scoped_and_does_not_leak_to_next_call(
    monkeypatch, provider, code, instruction,
):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    configure_provider(monkeypatch, generator, provider)
    submitted = []
    def respond(purpose, payload, _call):
        if purpose == "generation":
            submitted.append(payload)
            return {"questions": [mcq(2)]}
        return {"verdicts": [verdict()]}
    calls = transport(monkeypatch, respond)
    feedback = [
        {"slot_index": 2, "code": code, "instruction": "PRIVATE_INJECTED_PROMPT", "api_key": "PRIVATE_CALLER_SECRET"},
        {"slot_index": 2, "code": code},
        {"slot_index": 1, "code": "SEMANTIC_WRONG_ANSWER"},
        *[{"slot_index": 2, "code": marker} for marker in (
            "SEMANTIC_BLOOM_RELABELLED", "LEXICAL_REVIEW_REQUIRED", "SEMANTIC_REPAIR_DEFERRED",
            "NINEROUTER_UNFILLED_SLOTS", "PRIVATE_UNRECOGNIZED_REASON")],
        {"slot_index": True, "code": code}, {"slot_index": 2, "code": [code]}, "PRIVATE_RAW_FEEDBACK",
    ]
    output = await generator.generate_questions([slot(2)], [source], repair_feedback=feedback)
    assert len(output.questions) == 1
    hints = generation_feedback(submitted[0])
    assert [(hint["slot_index"], hint["code"]) for hint in hints] == [(2, code)]
    assert instruction in hints[0]["instruction"]
    assert generator.last_diagnostics == []
    assert "PRIVATE_" not in json.dumps(calls, ensure_ascii=False)
    await generator.generate_questions([slot(2)], [source])
    assert generation_feedback(submitted[1]) == []
    assert generator.last_diagnostics == []
