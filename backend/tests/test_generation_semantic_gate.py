"""Offline integration tests for generation followed by independent review."""
import asyncio
import json
from types import SimpleNamespace
import uuid

import httpx
import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.services import generation_fallback as fallback
from app.services import semantic_verifier
from app.services.llm_generator import GenerationError, LLMGenerator
from app.services.question_quality import evidence_coverage_issue
from test_theory_mixed_regressions import _slot as theory_slot, _theory_question


@pytest.fixture(autouse=True)
def isolated_semantic_settings(monkeypatch):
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
    fallback.BUDGETS.clear()
    fallback.COOLDOWNS.clear()


def chunk(content=None, identity=None):
    content = content or "Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ."
    return DocumentChunk(
        id=identity or uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0,
        content=content, token_count=max(1, len(content) // 4), char_start=0, char_end=len(content),
        content_sha256="semantic-gate", vector_id=str(uuid.uuid4()),
        embedding_model="unit", embedding_dimension=768,
    )


def slot(index=1):
    return {"slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh",
            "allowed_bloom_levels": ["Remember", "Understand"], "preferred_evidence_ids": ["C1S1"]}


def mcq(index=1, *, wrong=False, alternate=False):
    options = ["Định danh duy nhất một hàng trong bảng dữ liệu quan hệ",
               "Định danh duy nhất toàn bộ bảng trong một cơ sở dữ liệu",
               "Sắp xếp bảng dữ liệu theo chữ cái", "Khôi phục dữ liệu sau sự cố"]
    answer_index = 1 if wrong else 0
    return {
        "slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh", "bloom_level": "Remember",
        "stem": ("Khóa chính của bảng dữ liệu quan hệ được dùng để định danh đối tượng nào?" if alternate else
                 "Trong bảng dữ liệu quan hệ, khóa chính định danh đối tượng nào?"),
        "options": [{"text": text, "is_correct": i == answer_index} for i, text in enumerate(options)],
        "answer_text": options[answer_index], "explanation": "PRIVATE_TEACHER_EXPLANATION", "rubric": [],
        "sources": [{"evidence_id": "C1S1"}],
    }


def verdict(candidate_id=1, *, kind="MCQ", truth="TRUE", bloom="Remember", **changes):
    return {"candidate_id": candidate_id,
            "option_verdicts": ["CORRECT", "INCORRECT", "INCORRECT", "INCORRECT"] if kind == "MCQ" else [],
            "statement_truth": "NOT_APPLICABLE" if kind == "MCQ" else truth,
            "actual_bloom": bloom, "grounded": True, "self_contained": True,
            "citations_relevant": True, "answer_supported": True,
            "duplicate_of_candidate_id": None, "duplicate_of_prior_index": None, **changes}


def is_review(payload):
    if "generationConfig" in payload:
        return "verdicts" in payload["generationConfig"]["responseSchema"]["properties"]
    if "json_schema" in payload.get("response_format", {}):
        return payload["response_format"]["json_schema"]["name"] == "question_review"
    return "\"verdicts\"" in payload["messages"][-1]["content"].split("\nJSON schema:")[-1]


def review_data(payload):
    if "contents" in payload:
        text = payload["contents"][0]["parts"][0]["text"].split("\n", 1)[1]
    else:
        text = payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0]
    return json.loads(text)


def generation_slot_ids(payload):
    if "contents" in payload:
        text = payload["contents"][0]["parts"][0]["text"]
        slots = json.loads(text.split("giữ nguyên slot_index:\n", 1)[1].split("\n\n", 1)[0])
    else:
        slots = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0])["slots"]
    return [item["slot_index"] for item in slots]


def configure_provider(monkeypatch, generator, provider):
    if provider == "gemini":
        monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    elif provider == "groq":
        monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
        monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", True)
        generator.api_key = ""


def provider_response(payload, body):
    content = json.dumps(body, ensure_ascii=False)
    if "contents" in payload:
        envelope = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 50, "totalTokenCount": 150}}
    else:
        envelope = {"choices": [{"finish_reason": "stop", "message": {"content": content}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}}
    return httpx.Response(200, json=envelope)


@pytest.mark.asyncio
async def test_apivn_reserves_completion_room_for_reasoning_and_json(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    calls = []

    async def post(self, url, *, json, headers):
        reviewing = is_review(json)
        calls.append("review" if reviewing else "generation")
        if json["max_tokens"] < 4300:
            return httpx.Response(200, json={
                "choices": [{"finish_reason": "length", "message": {"content": None}}],
                "usage": {"completion_tokens": json["max_tokens"],
                          "completion_tokens_details": {"reasoning_tokens": json["max_tokens"]}},
            })
        return provider_response(json, {"verdicts": [verdict()]} if reviewing else {"questions": [mcq()]})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    generator = LLMGenerator(use_mock=False)
    result = await generator.generate_questions([slot()], [chunk()])
    assert len(result.questions) == 1
    assert calls == ["generation", "review"]


@pytest.mark.asyncio
async def test_apivn_splits_truncated_group_to_preserve_all_slots(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_BATCH_SIZE", 2)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    generation_groups = []

    async def post(self, url, *, json, headers):
        if is_review(json):
            return provider_response(json, {"verdicts": [verdict()]})
        indices = generation_slot_ids(json)
        generation_groups.append(indices)
        if len(indices) > 1:
            return httpx.Response(200, json={
                "choices": [{"finish_reason": "length", "message": {"content": None}}],
            })
        return provider_response(json, {"questions": [mcq(indices[0], alternate=indices[0] == 2)]})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    generator = LLMGenerator(use_mock=False)
    result = await generator.generate_questions([slot(), slot(2)], [chunk()])
    assert [question.slot_index for question in result.questions] == [1, 2]
    assert generation_groups[-2:] == [[1], [2]]


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [5, 10, 15, 20, 50])
async def test_apivn_ladder_keeps_every_requested_slot_after_truncated_reviews(monkeypatch, count):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_BATCH_SIZE", 4)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    generation_groups = []
    review_sizes = []

    async def post(self, url, *, json, headers):
        if not is_review(json):
            indices = generation_slot_ids(json)
            generation_groups.append(indices)
            return provider_response(json, {"questions": [mcq(index) for index in indices]})
        candidates = review_data(json)["candidates"]
        review_sizes.append(len(candidates))
        if len(candidates) > 2:
            return httpx.Response(200, json={
                "choices": [{"finish_reason": "length", "message": {"content": None}}],
            })
        return provider_response(json, {"verdicts": [verdict(item["candidate_id"]) for item in candidates]})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    slots = [slot(index) for index in range(1, count + 1)]
    generator = LLMGenerator(use_mock=False)
    result = await generator.generate_questions(slots, [chunk()])
    assert [question.slot_index for question in result.questions] == list(range(1, count + 1))
    assert [index for group in generation_groups for index in group] == list(range(1, count + 1))
    assert 4 in review_sizes and 2 in review_sizes


@pytest.mark.asyncio
async def test_apivn_claim_timeout_does_not_block_the_next_generation_group(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_BATCH_SIZE", 1)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)
    current_slot = None
    timeouts = 0

    async def no_delay(_):
        pass

    async def post(self, url, *, json, headers):
        nonlocal current_slot, timeouts
        if not is_review(json):
            current_slot = generation_slot_ids(json)[0]
            return provider_response(json, {"questions": [mcq(current_slot)]})
        if "claims" not in json["messages"][-1]["content"].split("\nJSON schema:")[-1]:
            return provider_response(json, {"verdicts": [verdict()]})
        if current_slot == 1:
            timeouts += 1
            raise httpx.ReadTimeout("simulated claim timeout")
        quote = review_data(json)["evidence"][0]["quote"]
        return provider_response(json, {"verdicts": [{"candidate_id": 1, "claims": [{
            "claim": quote, "status": "SUPPORTED", "evidence_id": "E1", "quote": quote}]}]})

    monkeypatch.setattr(semantic_verifier.asyncio, "sleep", no_delay)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    generator = LLMGenerator(use_mock=False)
    result = await generator.generate_questions([slot(), slot(2)], [chunk()], defer_semantic_repair=True)
    assert [question.slot_index for question in result.questions] == [2]
    assert generator.last_stop_error is None
    assert timeouts == 2
    assert any(item["code"] == "SEMANTIC_CLAIM_TIMEOUT" and item["slot_index"] == 1
               for item in generator.last_diagnostics)


@pytest.mark.asyncio
async def test_apivn_repairs_only_explanation_then_checks_claims_again(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-secret")
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    rewritten = "Khóa chính định danh duy nhất một hàng."

    def respond(purpose, payload, call):
        if call == 1:
            return {"questions": [mcq()]}
        if call == 2:
            return {"verdicts": [verdict()]}
        if call == 4:
            return {"verdicts": [{"candidate_id": 1, "explanation": rewritten}]}
        item = review_data(payload)["candidates"][0]
        if call == 5:
            assert item["explanation"] == rewritten
        return {"verdicts": [{"candidate_id": 1, "claims": [{
            "claim": "Định danh hàng", "status": "SUPPORTED" if call == 5 else "NOT_ENOUGH_INFO",
            "evidence_id": "E1", "quote": source.content,
        }]}]}

    calls = transport(monkeypatch, respond)
    result = await generator.generate_questions([slot()], [source])
    assert len(calls) == 5
    assert len(result.questions) == 1
    assert result.questions[0].explanation == rewritten
    assert result.questions[0].answer_text == mcq()["answer_text"]
    assert [e.get("review_stage") for e in generator.last_provider_events] == [
        None, "blind_answer", "claims", "explanation_repair", "claims",
    ]


def transport(monkeypatch, respond):
    calls = []

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            purpose = "review" if is_review(json) else "generation"
            calls.append({"purpose": purpose, "payload": json, "url": url})
            body = respond(purpose, json, len(calls))
            if isinstance(body, BaseException):
                raise body
            if isinstance(body, httpx.Response):
                return body
            return provider_response(json, body)

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    return calls


@pytest.mark.asyncio
async def test_real_repair_keeps_second_semantically_correct_alternative_and_peer(monkeypatch):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    slots = [slot(), slot(2)]
    wrong, correct, peer = mcq(wrong=True), mcq(alternate=True), mcq(2)
    # The first proposal really passes the old lexical checks. The independent
    # solver, rather than changed schema/word overlap, must reject its answer.
    local = generator._validate_partial_output({"questions": [wrong]}, [slots[0]],
                                                generator._build_evidence_catalog([source]))
    assert len(local) == 1 and not generator.last_diagnostics

    def respond(purpose, payload, call):
        if call == 1:
            return {"questions": []}
        if purpose == "generation":
            request = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0])
            assert request["candidates_per_slot"] == 2
            return {"questions": [wrong, correct, peer]}
        assert [item["candidate_id"] for item in review_data(payload)["candidates"]] == [1, 2, 3]
        return {"verdicts": [verdict(), verdict(2, duplicate_of_candidate_id=1), verdict(3)]}

    calls = transport(monkeypatch, respond)
    output = await fallback.groq_generate(generator, slots, [source], "vi", [], provider="ninerouter")
    assert [(q.slot_index, q.stem) for q in output.questions] == [(1, correct["stem"]), (2, peer["stem"])]
    assert output.questions[0].answer_text == correct["answer_text"]
    assert generator.last_repair_count == 1
    assert [item["purpose"] for item in calls] == ["generation", "generation", "review"]
    assert any(item["code"] == "SEMANTIC_WRONG_ANSWER" and item["candidate_id"] == 1
               for item in generator.last_diagnostics)


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled, truth, missing, expected", [
    (True, "TRUE", False, True), (True, "FALSE", False, False),
    (True, "TRUE", True, False), (False, "TRUE", False, False),
])
async def test_actual_theory_generation_requires_independent_decidable_review(monkeypatch, enabled, truth, missing, expected):
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", enabled)
    generator, candidate = LLMGenerator(api_key="unit-gemini-secret"), _theory_question()
    assert evidence_coverage_issue(candidate) == "LOW_EVIDENCE_STEM_COVERAGE"
    source = chunk(candidate.sources[0].evidence_quote, candidate.sources[0].chunk_id)
    raw = candidate.model_dump(mode="json")
    raw["sources"] = [{"evidence_id": "C1S1"}]

    def respond(purpose, _payload, _call):
        if purpose == "generation":
            return {"questions": [raw]}
        return {"verdicts": [] if missing else [verdict(kind="TRUE_FALSE", truth=truth, bloom="Analyze")]}

    calls = transport(monkeypatch, respond)
    if expected:
        output = await generator.generate_questions([theory_slot()], [source])
        assert len(output.questions) == 1 and output.questions[0].answer_text == "TRUE"
    else:
        with pytest.raises(GenerationError):
            await generator.generate_questions([theory_slot()], [source])
        assert generator._fallback_accepted == {}
    assert any(item["purpose"] == "review" for item in calls) is enabled
    if enabled:
        assert any(item["code"] == "LEXICAL_REVIEW_REQUIRED" for item in generator.last_diagnostics)
    if enabled and not expected:
        expected_code = "SEMANTIC_REVIEW_INVALID_VERDICT" if missing else "SEMANTIC_WRONG_ANSWER"
        assert any(item["code"] == expected_code for item in generator.last_diagnostics)


@pytest.mark.asyncio
async def test_review_transport_failure_preserves_only_already_reviewed_peer(monkeypatch):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()

    def respond(purpose, _payload, call):
        if purpose == "generation":
            return {"questions": [mcq(), mcq(2)] if call == 1 else [mcq(2)]}
        if call == 2:
            return {"verdicts": [verdict()]}
        return httpx.ConnectError("PRIVATE_PROVIDER_ERROR")

    calls = transport(monkeypatch, respond)
    output = await generator.generate_questions([slot(), slot(2)], [source])
    assert [q.slot_index for q in output.questions] == [1]
    assert generator.last_stop_error.code == "SEMANTIC_REVIEW_UNAVAILABLE"
    assert [q.slot_index for q in generator._fallback_accepted.values()] == [1]
    assert [item["purpose"] for item in calls] == ["generation", "review", "generation", "review"]
    assert generator.last_provider_call_count == 4
    assert "PRIVATE_PROVIDER_ERROR" not in json.dumps(generator.last_provider_events)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["http_503", "read_timeout", "truncated_output"])
async def test_apivn_review_retries_one_transient_failure(monkeypatch, failure):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-secret")
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    async def no_delay(_):
        return None
    monkeypatch.setattr(semantic_verifier.asyncio, "sleep", no_delay)

    def respond(purpose, _payload, call):
        if purpose == "generation":
            return {"questions": [mcq()]}
        if call == 2:
            if failure == "read_timeout":
                raise httpx.ReadTimeout("simulated APIVN read timeout")
            if failure == "truncated_output":
                return httpx.Response(200, json={
                    "choices": [{"finish_reason": "length", "message": {"content": None}}],
                })
            return httpx.Response(503, json={"error": {"message": "temporarily unavailable"}})
        return {"verdicts": [verdict()]}

    calls = transport(monkeypatch, respond)
    output = await generator.generate_questions([slot()], [source])
    assert [item["purpose"] for item in calls] == ["generation", "review", "review"]
    assert len(output.questions) == 1
    assert [event.get("http_status") for event in generator.last_provider_events] == [
        200, {"http_503": 503, "truncated_output": 200, "read_timeout": None}[failure], 200
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini", "apivn"])
async def test_real_provider_path_reviews_blindly_and_releases_shared_semaphore(monkeypatch, provider):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    generator.provider_semaphore = asyncio.Semaphore(1)
    if provider == "apivn":
        monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
        monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-secret")
    elif provider == "gemini":
        monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    elif provider == "groq":
        monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
        monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", True)
        generator.api_key = ""

    apivn_permits = fallback.APIVN_PROVIDER_SEMAPHORE._value

    def respond(purpose, payload, _call):
        if provider == "apivn":
            assert fallback.APIVN_PROVIDER_SEMAPHORE._value == apivn_permits - 1
        else:
            assert generator.provider_semaphore._value == 0
        if purpose == "generation":
            return {"questions": [mcq()]}
        data = review_data(payload)
        candidate = data["candidates"][0]
        assert set(candidate) == {"candidate_id", "question_type", "stem", "options", "evidence_ids"}
        assert candidate["options"] == [option["text"] for option in mcq()["options"]]
        assert data["evidence"][0]["quote"] == source.content
        assert "PRIVATE_TEACHER_EXPLANATION" not in json.dumps(payload)
        return {"verdicts": [verdict()]}

    calls = transport(monkeypatch, respond)
    # In particular, Gemini must not hold this semaphore while entering the
    # review. A nested acquisition fails this bounded integration test.
    output = await asyncio.wait_for(generator.generate_questions([slot()], [source]), timeout=2)
    assert len(output.questions) == 1
    assert [item["purpose"] for item in calls] == ["generation", "review"]
    if provider == "apivn":
        assert {item["url"] for item in calls} == {"https://apivn.vn/v1/chat/completions"}
        assert {item["payload"]["model"] for item in calls} == {"deepseek-v4.1-flash"}
        assert all(item["payload"]["response_format"] == {"type": "json_object"} for item in calls)
    assert generator.provider_semaphore._value == 1
    assert fallback.APIVN_PROVIDER_SEMAPHORE._value == apivn_permits
    assert generator.last_provider_call_count == 2
    assert [item["provider"] for item in generator.last_provider_events] == [provider, provider]
    assert generator.last_provider_events[1]["purpose"] == "semantic_review"
    assert generator.last_question_provenance[0]["provider"] == provider


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
async def test_defer_flag_preserves_peers_without_repairing_semantic_rejections(monkeypatch, provider):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    configure_provider(monkeypatch, generator, provider)

    def respond(purpose, payload, _call):
        if purpose == "generation":
            return {"questions": [mcq(index, wrong=index == 2) for index in generation_slot_ids(payload)]}
        return {"verdicts": [verdict(item["candidate_id"]) for item in review_data(payload)["candidates"]]}

    calls = transport(monkeypatch, respond)
    output = await generator.generate_questions([slot(), slot(2)], [source], defer_semantic_repair=True)
    assert [q.slot_index for q in output.questions] == [1]
    assert [item["purpose"] for item in calls] == ["generation", "review"]
    assert generator.last_repair_count == 0
    assert any(item["code"] == "SEMANTIC_WRONG_ANSWER" and item["slot_index"] == 2
               for item in generator.last_diagnostics)
    assert any(item["code"] == "SEMANTIC_REPAIR_DEFERRED" and item["slot_index"] == 2
               for item in generator.last_diagnostics)
    assert generator.last_provider_events[1]["actual_bloom_summary"] == {
        "accepted": {"Remember": 1}, "rejected": {"Remember": 1}, "unclassified_rejected": 0}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
async def test_deferred_semantic_slot_does_not_consume_local_schema_repair(monkeypatch, provider):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    configure_provider(monkeypatch, generator, provider)
    generation_requests = []
    # Groq uses groups of two; the larger providers can exercise a retained
    # peer, a semantic failure and a schema failure in the same request.
    schema_index = 2 if provider == "groq" else 3
    semantic_index = 1 if provider == "groq" else 2
    requested_slots = [slot(index) for index in range(1, schema_index + 1)]

    def respond(purpose, payload, _call):
        if purpose == "generation":
            requested = generation_slot_ids(payload)
            generation_requests.append(requested)
            if len(generation_requests) == 1:
                broken = mcq(schema_index)
                broken["options"] = broken["options"][:1]
                return {"questions": [*([mcq()] if provider != "groq" else []),
                                       mcq(semantic_index, wrong=True), broken]}
            assert requested == [schema_index]
            return {"questions": [mcq(schema_index)]}
        return {"verdicts": [verdict(item["candidate_id"]) for item in review_data(payload)["candidates"]]}

    calls = transport(monkeypatch, respond)
    output = await generator.generate_questions(requested_slots, [source], defer_semantic_repair=True)
    assert [q.slot_index for q in output.questions] == ([2] if provider == "groq" else [1, 3])
    assert generation_requests == [list(range(1, schema_index + 1)), [schema_index]]
    assert [item["purpose"] for item in calls] == ["generation", "review", "generation", "review"]
    assert generator.last_repair_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
@pytest.mark.parametrize("missing_verdict", [False, True])
async def test_all_deferred_candidates_fail_closed_without_inner_retry(monkeypatch, provider, missing_verdict):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()
    configure_provider(monkeypatch, generator, provider)

    def respond(purpose, _payload, _call):
        if purpose == "generation":
            return {"questions": [mcq(wrong=True)]}
        return {"verdicts": [] if missing_verdict else [verdict()]}

    calls = transport(monkeypatch, respond)
    with pytest.raises(GenerationError) as caught:
        await generator.generate_questions([slot()], [source], defer_semantic_repair=True)
    assert caught.value.code == "NO_VALID_QUESTIONS"
    assert [item["purpose"] for item in calls] == ["generation", "review"]
    assert generator.last_repair_count == 0
    assert not generator._primary_accepted and not getattr(generator, "_fallback_accepted", {})


@pytest.mark.asyncio
async def test_defer_flag_resets_to_service_default_on_each_call(monkeypatch):
    generator, source = LLMGenerator(api_key="unit-gemini-secret"), chunk()

    def respond(purpose, payload, _call):
        if purpose == "generation":
            return {"questions": [mcq(index, wrong=index == 2) for index in generation_slot_ids(payload)]}
        return {"verdicts": [verdict(item["candidate_id"]) for item in review_data(payload)["candidates"]]}

    calls = transport(monkeypatch, respond)
    first = await generator.generate_questions([slot(), slot(2)], [source], defer_semantic_repair=True)
    assert [q.slot_index for q in first.questions] == [1]
    assert len(calls) == 2 and generator.last_repair_count == 0
    second = await generator.generate_questions([slot(), slot(2)], [source])
    assert [q.slot_index for q in second.questions] == [1]
    assert len(calls) == 6 and generator.last_repair_count == 1


def test_review_rubric_requires_operations_beyond_decorative_scenarios_and_benefit_lookup():
    # This locks in the operational criteria; live blind probes assess whether
    # a provider follows them on real questions.
    rubric = semantic_verifier.REVIEW_INSTRUCTION.casefold()
    for criterion in ("decorative", "benefit lookup", "generic", "discriminating",
                      "at least two", "feasible", "pros and cons", "motto"):
        assert criterion in rubric


def test_review_requires_case_evidence_before_diagnosing_an_actors_knowledge_or_motive():
    rubric = semantic_verifier.REVIEW_INSTRUCTION.casefold()
    assert "knowledge, training, motive or misunderstanding solely from difficulty or failure" in rubric
    assert "explicit discriminating evidence printed in the case" in rubric
    assert "unsupported diagnosis, set grounded=false" in rubric


def evaluate_packet(profile="BALANCED"):
    generator = LLMGenerator(api_key="unit-gemini-secret")
    source = chunk(
        "Nếu một thay đổi trong giao dịch thất bại, rollback phải ngăn dữ liệu bị lưu một phần. "
        "Không giữ giao dịch mở khi chờ dịch vụ qua mạng vì điều đó kéo dài thời gian giữ tài nguyên."
    )
    requested = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
                 "allowed_bloom_levels": ["Evaluate", "Create"], "exam_profile": profile}
    return generator, source, generator.plan_source_focus([requested], [source])


def test_gioi_learning_task_allows_printed_case_assumptions_but_requires_sourced_subject_rules():
    _generator, _source, slots = evaluate_packet()
    task = slots[0]["learning_task"].casefold()
    for requirement in ("at least two", "rule-compliant", "hypothetical", "fully printed in the stem",
                        "pros and cons", "subject rules", "never quoted evidence"):
        assert requirement in task
    assert "do not invent a priority" not in task


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
async def test_generation_prompts_allow_explicit_case_tradeoffs_without_fabricating_domain_rules(monkeypatch, provider):
    generator, source, slots = evaluate_packet()
    if provider == "gemini":
        configure_provider(monkeypatch, generator, provider)
        calls = transport(monkeypatch, lambda *_: GenerationError("PROMPT_CAPTURE", "unit prompt capture"))
        with pytest.raises(GenerationError) as caught:
            await generator.generate_questions(slots, [source])
        assert caught.value.code == "PROMPT_CAPTURE"
        assert len(calls) == 1
        system = calls[0]["payload"]["contents"][0]["parts"][0]["text"].split("Ngôn ngữ yêu cầu:", 1)[0].casefold()
        for requirement in ("ít nhất hai phương án", "cùng tuân thủ", "quy tắc chuyên môn", "ưu nhược điểm",
                            "giả định", "in đầy đủ trong stem", "ưu tiên", "không gán"):
            assert requirement in system
    else:
        payload, catalog, _tokens = fallback.compact_payload(
            generator, slots, generator._build_evidence_catalog([source]), [], provider=provider)
        system = payload["messages"][0]["content"].casefold()
        for requirement in ("at least two", "rule-compliant", "hypothetical case", "fully printed in the stem",
                            "pros and cons", "subject rules", "case assumptions", "never quoted evidence"):
            assert requirement in system
        assert all(source.content[item["evidence_start"]:item["evidence_end"]] == item["evidence_quote"]
                   for item in catalog.values())


def test_theory_learning_task_requires_new_argument_judgement_instead_of_operational_plans():
    _generator, _source, slots = evaluate_packet("THEORY")
    task = slots[0]["learning_task"].casefold()
    assert "rival arguments or interpretations" in task and "new argument" in task
    assert "rival assessments" in task and "sourced criterion" in task
    assert "at least two rule-compliant feasible alternatives" not in task


@pytest.mark.asyncio
@pytest.mark.parametrize("profile", ["THEORY", "BALANCED"])
@pytest.mark.parametrize("provider", ["ninerouter", "groq", "gemini"])
async def test_evaluate_prompt_routes_theory_and_conceptual_sources_to_critical_arguments(monkeypatch, profile, provider):
    generator, source, slots = evaluate_packet(profile)
    if provider == "gemini":
        configure_provider(monkeypatch, generator, provider)
        calls = transport(monkeypatch, lambda *_: GenerationError("PROMPT_CAPTURE", "unit prompt capture"))
        with pytest.raises(GenerationError):
            await generator.generate_questions(slots, [source])
        system = calls[0]["payload"]["contents"][0]["parts"][0]["text"].split("Ngôn ngữ yêu cầu:", 1)[0].casefold()
        if profile == "THEORY":
            assert "bốn nhận định hoặc lý lẽ cạnh tranh" in system
            assert "lập luận hoặc cách diễn giải mới" in system
            assert "không ép tạo kế hoạch vận hành" in system
            assert "bốn lựa chọn là bốn giải pháp" not in system
        else:
            assert "bốn lựa chọn là bốn giải pháp" in system
            assert "nguồn thiên về khái niệm hoặc nhân văn" in system
            assert "phản biện lập luận" in system
    else:
        payload, _catalog, _tokens = fallback.compact_payload(
            generator, slots, generator._build_evidence_catalog([source]), [], provider=provider)
        system = payload["messages"][0]["content"].casefold()
        if profile == "THEORY":
            assert "four rival assessments" in system
            assert "new argument or interpretation" in system
            assert "do not require operational plans" in system
            assert "put four distinct plans" not in system
        else:
            assert "put four distinct plans" in system
            assert "conceptual or humanities" in system
            assert "critical argument" in system


def test_reviewer_accepts_critical_argument_evaluation_or_real_tradeoff_comparison():
    rubric = semantic_verifier.REVIEW_INSTRUCTION.casefold()
    assert "critical evaluation of a new argument or interpretation" in rubric
    assert "either" in rubric and "at least two feasible" in rubric
    assert "literal motto" in rubric and "only feasible plan is not evaluate" in rubric
