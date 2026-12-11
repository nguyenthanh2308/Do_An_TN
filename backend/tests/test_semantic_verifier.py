"""Offline checks for independent answer review; run with --noconftest."""
import asyncio
import json
from types import SimpleNamespace
import uuid

import httpx
import pytest

from app.core.config import settings
from app.schemas.question import GeneratedQuestion
from app.services import semantic_verifier as review
from app.services.llm_generator import GenerationError
from app.services.llm_generator import LLMGenerator


def question(slot=1, kind="MCQ", answer="TRUE", bloom="Remember", ability="trung_binh"):
    quote = "Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ."
    return GeneratedQuestion.model_validate({
        "slot_index": slot, "question_type": kind, "ability_level": ability, "bloom_level": bloom,
        "stem": ("Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ."
                 if kind == "TRUE_FALSE" else "Khóa chính trong bảng dữ liệu quan hệ có vai trò gì?"),
        "options": ([{"text": text, "is_correct": index == 0} for index, text in enumerate([
            "Định danh duy nhất một hàng", "Mã hóa hàng", "Xóa mọi hàng", "Sao lưu ổ đĩa"])]
                    if kind == "MCQ" else []),
        "answer_text": "Định danh duy nhất một hàng" if kind == "MCQ" else answer,
        "explanation": "SECRET_TEACHER_EXPLANATION",
        "rubric": [{"description": "Giải thích đúng vai trò", "points": 1}] if kind == "ESSAY" else [],
        "sources": [{"chunk_id": uuid.UUID(int=1), "evidence_start": 0,
                     "evidence_end": len(quote), "evidence_quote": quote}],
    })


def slot_for(q):
    return {"slot_index": q.slot_index, "question_type": q.question_type,
            "ability_level": q.ability_level, "allowed_bloom_levels": {
                "trung_binh": ["Remember", "Understand"], "kha": ["Apply", "Analyze"],
                "gioi": ["Evaluate", "Create"],
            }[q.ability_level]}


def test_raw_citation_cannot_add_an_unsent_quote_from_the_same_chunk():
    candidate = question()
    raw = candidate.model_dump()
    original = raw["sources"][0]
    catalog = {"C1S1": original.copy()}
    raw["sources"] = [{**original, "evidence_quote": "Unsent text"}]
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.last_diagnostics = []

    assert generator._validate_partial_output({"questions": [raw]}, [slot_for(candidate)], catalog) == []
    assert generator.last_diagnostics == [{"code": "UNKNOWN_EVIDENCE_ID"}]


def verdict(candidate_id=1, kind="MCQ", **changes):
    value = {"candidate_id": candidate_id,
             "option_verdicts": ["CORRECT", "INCORRECT", "INCORRECT", "INCORRECT"] if kind == "MCQ" else [],
             "statement_truth": "TRUE" if kind == "TRUE_FALSE" else "NOT_APPLICABLE",
             "actual_bloom": "Remember", "grounded": True, "self_contained": True,
             "citations_relevant": True, "answer_supported": True,
             "duplicate_of_candidate_id": None, "duplicate_of_prior_index": None}
    return {**value, **changes}


@pytest.fixture(autouse=True)
def fake_provider_settings(monkeypatch):
    # Tokenizer initialization may download its vocabulary; keep tests offline.
    monkeypatch.setattr(review.tiktoken, "get_encoding", lambda _: SimpleNamespace(
        encode=lambda value, **_: list(value.encode("utf-8"))[:len(value) // 4]))
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "unit-router-secret")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-groq-secret")
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "GROQ_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "GEMINI_GENERATION_TPM_BUDGET", 100000)


def test_blind_review_hides_selected_answer_explanation_and_claimed_bloom():
    candidates = [question(), question(1), question(2, "TRUE_FALSE", "FALSE")]
    payload, tokens = review.build_review_payload(candidates, "ninerouter")
    raw = payload["messages"][-1]["content"].split("\nJSON schema:")[0]
    data = json.loads(raw)
    assert [item["candidate_id"] for item in data["candidates"]] == [1, 2, 3]
    assert data["candidates"][0] == {
        "candidate_id": 1, "question_type": "MCQ", "stem": candidates[0].stem,
        "options": [option.text for option in candidates[0].options], "evidence_ids": ["E1"]}
    assert data["candidates"][2]["options"] == []
    assert len(data["evidence"]) == 1
    assert data["evidence"][0]["quote"] == candidates[0].sources[0].evidence_quote
    assert "answer_text" not in data["candidates"][2]
    assert not any(key in raw for key in ("is_correct", "correct_index", "answer_text", "explanation", "bloom_level"))
    assert "SECRET_TEACHER_EXPLANATION" not in json.dumps(payload)
    assert tokens > payload["max_tokens"]


def test_review_preserves_whole_quotes_and_bounds_prior_context():
    q = question()
    q.sources[0].evidence_quote = "Nguyên văn dài.\n" * 100
    q.sources[0].evidence_end = len(q.sources[0].evidence_quote)
    payload, _ = review.build_review_payload([q], "ninerouter", existing_stems=[str(i) for i in range(60)])
    data = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:")[0])
    assert data["evidence"][0]["quote"] == q.sources[0].evidence_quote
    assert len(data["prior_stems"]) == 50
    assert data["prior_stems"][0] == {"prior_index": 1, "stem": "10"}


@pytest.mark.asyncio
async def test_precheck_rejects_explicit_wrong_key_without_spending_judge_request():
    q, gen = question(), generator()
    q.explanation = "Đáp án đúng: B. Vì bảng lưu dữ liệu."
    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert accepted == []
    assert diagnostics == [{"code": "EXPLICIT_ANSWER_KEY_CONFLICT", "slot_index": 1}]
    assert gen.last_provider_call_count == 0
    assert review._explicit_key_conflict(q)
    q.explanation = "Phương án B sai; đáp án đúng là A vì khóa chính định danh hàng."
    assert not review._explicit_key_conflict(q)


@pytest.mark.asyncio
async def test_oversized_review_splits_before_request_and_preserves_prior_context(monkeypatch):
    from app.services.llm_generator import GenerationError
    from app.services import generation_fallback

    first, second = question(1), question(2)
    second.stem = "Mỗi hàng trong bảng quan hệ được khóa chính nhận diện như thế nào?"
    gen = generator()
    original = review.build_review_payload

    def bounded(candidates, *args, **kwargs):
        if len(candidates) > 1:
            raise GenerationError("GENERATION_BUDGET_TOO_LARGE", "Synthetic review token bound")
        return original(candidates, *args, **kwargs)

    monkeypatch.setattr(review, "build_review_payload", bounded)
    async def reserve(_name, tokens):
        return [0, tokens]
    monkeypatch.setattr(generation_fallback, "reserve", reserve)
    body = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(
        {"verdicts": [verdict()]})}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
    calls = install_transport(monkeypatch, body)

    accepted, diagnostics = await review.verify_candidates(
        gen, [first, second], [slot_for(first), slot_for(second)], "ninerouter")
    assert accepted == [first, second] and diagnostics == []
    requests = [call["payload"] for call in calls if "payload" in call]
    assert len(requests) == gen.last_provider_call_count == 2
    second_data = json.loads(requests[1]["messages"][-1]["content"].split("\nJSON schema:")[0])
    assert second_data["prior_stems"] == [{"prior_index": 1, "stem": first.stem}]
    assert [event["purpose"] for event in gen.last_provider_events] == ["semantic_review"] * 2


@pytest.mark.asyncio
async def test_split_review_keeps_verified_peer_and_stops_when_later_half_fails(monkeypatch):
    from app.services import generation_fallback

    first, second = question(1), question(2)
    second.stem = "Mỗi hàng trong bảng quan hệ được khóa chính nhận diện như thế nào?"
    gen = generator()
    original = review.build_review_payload

    def bounded(candidates, *args, **kwargs):
        if len(candidates) > 1:
            raise GenerationError("GENERATION_BUDGET_TOO_LARGE", "Synthetic review token bound")
        return original(candidates, *args, **kwargs)

    monkeypatch.setattr(review, "build_review_payload", bounded)
    async def reserve(_name, tokens):
        return [0, tokens]
    monkeypatch.setattr(generation_fallback, "reserve", reserve)
    calls = []

    class Client:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_):
            return False
        def __init__(self, **kwargs):
            pass
        async def post(self, url, *, json, headers):
            calls.append(json)
            if len(calls) == 2:
                return httpx.Response(503, json={"error": {"message": "private provider message"}})
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
                "message": {"content": json_module.dumps({"verdicts": [verdict()]})}}]})

    json_module = json
    monkeypatch.setattr(review.httpx, "AsyncClient", Client)
    accepted, diagnostics = await review.verify_candidates(
        gen, [first, second], [slot_for(first), slot_for(second)], "ninerouter")
    assert accepted == [first]
    assert gen.last_stop_error.code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
    assert {item["slot_index"] for item in diagnostics} == {2}
    assert all(item["code"] == "SEMANTIC_REVIEW_PROVIDER_ERROR" for item in diagnostics)
    assert len(calls) == 2 and gen.last_provider_call_count == 2


@pytest.mark.asyncio
async def test_single_oversized_review_fails_without_provider_request(monkeypatch):
    q, gen = question(), generator()
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 1)
    with pytest.raises(GenerationError) as caught:
        await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert caught.value.code == "SEMANTIC_REVIEW_BUDGET_TOO_LARGE"
    assert gen.last_provider_call_count == 0


@pytest.mark.parametrize("bad, code", [
    ({"option_verdicts": ["INCORRECT", "CORRECT", "INCORRECT", "INCORRECT"]}, "SEMANTIC_WRONG_ANSWER"),
    ({"option_verdicts": ["CORRECT", "CORRECT", "INCORRECT", "INCORRECT"]}, "SEMANTIC_AMBIGUOUS_OPTIONS"),
    ({"option_verdicts": ["CORRECT", "UNKNOWN", "INCORRECT", "INCORRECT"]}, "SEMANTIC_UNSUPPORTED_ANSWER"),
    ({"grounded": False}, "SEMANTIC_UNSUPPORTED_ANSWER"),
    ({"self_contained": False}, "SEMANTIC_MISSING_CASE_CONTEXT"),
    ({"citations_relevant": False}, "SEMANTIC_UNRELATED_CITATION"),
])
def test_bad_answer_or_ambiguity_rejects_only_that_candidate(bad, code):
    candidates = [question(), question(2)]
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(**bad), verdict(2)]}, candidates, [slot_for(q) for q in candidates])
    assert accepted == [candidates[1]]
    assert diagnostics == [{"code": code, "slot_index": 1, "candidate_id": 1}]


@pytest.mark.parametrize("field, value", [
    ("candidate_id", True), ("candidate_id", 1.0), ("candidate_id", "1"),
    ("grounded", "true"), ("grounded", 1), ("self_contained", None),
    ("duplicate_of_candidate_id", True), ("duplicate_of_prior_index", 1.0),
    ("option_verdicts", [True, False, False, False]),
])
def test_verdict_numbers_and_booleans_are_strict_and_peers_survive(field, value):
    candidates = [question(), question(2)]
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(**{field: value}), verdict(2)]}, candidates, [slot_for(q) for q in candidates])
    assert accepted == [candidates[1]]
    assert diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"


def test_missing_field_duplicate_verdict_and_missing_verdict_never_pass():
    q = question()
    incomplete = verdict()
    del incomplete["grounded"]
    for data in ({"verdicts": [incomplete]}, {"verdicts": [verdict(), verdict()]},
                 {"verdicts": []}, {"verdicts": [verdict()], "extra": True}, None):
        accepted, diagnostics = review.review_verdicts(data, [q], [slot_for(q)])
        assert accepted == []
        assert diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"


@pytest.mark.parametrize("answer, truth, expected", [
    ("TRUE", "TRUE", True), ("FALSE", "FALSE", True), ("FALSE", "TRUE", False),
    ("TRUE", "FALSE", False), ("FALSE", "UNKNOWN", False),
])
def test_true_false_compares_independent_truth_instead_of_answer_word_overlap(answer, truth, expected):
    q = question(kind="TRUE_FALSE", answer=answer)
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(kind="TRUE_FALSE", statement_truth=truth)]}, [q], [slot_for(q)])
    assert bool(accepted) is expected
    if not expected:
        assert diagnostics[0]["code"] == ("SEMANTIC_UNSUPPORTED_ANSWER" if truth == "UNKNOWN" else "SEMANTIC_WRONG_ANSWER")


def test_false_statement_cannot_be_decided_by_an_essay_or_mcq_verdict():
    q = question(kind="TRUE_FALSE", answer="FALSE")
    accepted, diagnostics = review.review_verdicts({"verdicts": [verdict()]}, [q], [slot_for(q)])
    assert accepted == []
    assert diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"


def test_recall_cannot_satisfy_high_bloom_slot_but_correct_allowed_label_can_change():
    q = question(bloom="Analyze", ability="kha")
    accepted, diagnostics = review.review_verdicts({"verdicts": [verdict()]}, [q], [slot_for(q)])
    assert accepted == [] and diagnostics[0]["code"] == "SEMANTIC_BLOOM_MISMATCH"
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(actual_bloom="Apply")]}, [q], [slot_for(q)])
    assert accepted[0].bloom_level == "Apply"
    assert q.bloom_level == "Analyze"
    assert diagnostics[0]["code"] == "SEMANTIC_BLOOM_RELABELLED"


def test_independent_candidate_ids_preserve_second_valid_alternative():
    candidates = [question(), question()]
    accepted, diagnostics = review.review_verdicts({"verdicts": [
        verdict(grounded=False), verdict(2, duplicate_of_candidate_id=1),
    ]}, candidates, [slot_for(candidates[0])])
    assert accepted == [candidates[1]]
    assert len(diagnostics) == 1 and diagnostics[0]["candidate_id"] == 1


def test_discarded_same_slot_alternative_cannot_reject_a_distinct_peer_as_duplicate():
    first, discarded, peer = question(), question(), question(2)
    first.stem = "Khóa chính định danh đối tượng gì?"
    discarded.stem = "Khóa chính cần tính duy nhất như thế nào?"
    peer.stem = discarded.stem
    accepted, diagnostics = review.review_verdicts({"verdicts": [
        verdict(), verdict(2), verdict(3, duplicate_of_candidate_id=2),
    ]}, [first, discarded, peer], [slot_for(first), slot_for(peer)])
    assert accepted == [first, peer]
    assert diagnostics == []


def test_duplicate_knowledge_only_rejects_when_it_refers_to_a_kept_or_prior_question():
    candidates = [question(), question(2)]
    accepted, diagnostics = review.review_verdicts({"verdicts": [
        verdict(), verdict(2, duplicate_of_candidate_id=1),
    ]}, candidates, [slot_for(q) for q in candidates])
    assert accepted == [candidates[0]]
    assert diagnostics[0]["code"] == "SEMANTIC_DUPLICATE_KNOWLEDGE"
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(duplicate_of_prior_index=1)]}, [candidates[0]], [slot_for(candidates[0])],
        existing_stems=["Khóa chính dùng để làm gì?"])
    assert accepted == [] and diagnostics[0]["code"] == "SEMANTIC_DUPLICATE_KNOWLEDGE"


@pytest.mark.parametrize("changes", [{"duplicate_of_candidate_id": 1}, {"duplicate_of_candidate_id": 2},
                                           {"duplicate_of_prior_index": 1}])
def test_unknown_self_or_future_duplicate_reference_is_invalid(changes):
    q = question()
    accepted, diagnostics = review.review_verdicts({"verdicts": [verdict(**changes)]}, [q], [slot_for(q)])
    assert accepted == [] and diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"


def test_essay_review_receives_answer_and_rubric_and_checks_both():
    q = question(kind="ESSAY", answer="Mỗi hàng có định danh duy nhất")
    payload, _ = review.build_review_payload([q], "groq")
    item = json.loads(payload["messages"][-1]["content"])["candidates"][0]
    assert item["candidate_answer"] == q.answer_text
    assert item["rubric"] == [criterion.model_dump() for criterion in q.rubric]
    accepted, diagnostics = review.review_verdicts(
        {"verdicts": [verdict(kind="ESSAY", answer_supported=False)]}, [q], [slot_for(q)])
    assert accepted == [] and diagnostics[0]["code"] == "SEMANTIC_UNSUPPORTED_ANSWER"


def generator():
    return SimpleNamespace(model_name="unit-model", api_key="unit-gemini-secret",
                           provider_semaphore=asyncio.Semaphore(1), last_provider_call_count=0,
                           last_provider_events=[])


def install_transport(monkeypatch, body, status=200, *, error=None, delay=0):
    calls = []

    class Client:
        def __init__(self, **kwargs):
            calls.append({"client_settings": kwargs})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            calls.append({"url": url, "payload": json})
            if error:
                raise error
            if delay:
                await asyncio.sleep(delay)
            return httpx.Response(status, json=body)

    monkeypatch.setattr(review.httpx, "AsyncClient", Client)
    return calls


@pytest.mark.asyncio
@pytest.mark.parametrize("status,reference,expected", [
    ("SUPPORTED", "E1", None),
    ("SUPPORTED", "E99", "SEMANTIC_CLAIM_INVALID_VERDICT"),
    ("CONTRADICTED", "E1", "SEMANTIC_CLAIM_CONTRADICTED"),
    ("NOT_ENOUGH_INFO", "", "SEMANTIC_CLAIM_INSUFFICIENT"),
])
async def test_claim_gate_runs_after_blind_answer_review(monkeypatch, status, reference, expected):
    q, gen = question(), generator()
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(gen, "api_key", "unit-gemini-key", raising=False)
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps({"verdicts": [verdict()]})}]}}]}
    calls = install_transport(monkeypatch, body)
    original_post = review.httpx.AsyncClient.post

    async def post(client, url, *, json, headers):
        prompt = json["contents"][0]["parts"][0]["text"]
        if q.explanation in prompt:
            body["candidates"][0]["content"]["parts"][0]["text"] = serialize_claims
        return await original_post(client, url, json=json, headers=headers)

    serialize_claims = json.dumps({"verdicts": [{"candidate_id": 1, "claims": [{
        "claim": "Vai trò của khóa chính", "status": status, "evidence_id": reference,
        "quote": q.sources[0].evidence_quote if reference else "",
    }]}]})
    monkeypatch.setattr(review.httpx.AsyncClient, "post", post)
    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "gemini")
    requests = [call["payload"] for call in calls if "payload" in call]
    assert len(requests) == 2
    assert q.explanation not in requests[0]["contents"][0]["parts"][0]["text"]
    assert q.explanation in requests[1]["contents"][0]["parts"][0]["text"]
    assert [event["review_stage"] for event in gen.last_provider_events] == ["blind_answer", "claims"]
    assert accepted == ([] if expected else [q])
    assert [diagnostic["code"] for diagnostic in diagnostics] == ([expected] if expected else [])


@pytest.mark.asyncio
@pytest.mark.parametrize("claim_status,expected_calls,expected_code", [
    ("NOT_ENOUGH_INFO", 4, "SEMANTIC_CLAIM_INSUFFICIENT"),
    ("CONTRADICTED", 2, "SEMANTIC_CLAIM_CONTRADICTED"),
])
async def test_apivn_unproven_explanation_stays_rejected_after_bounded_repair(
    monkeypatch, claim_status, expected_calls, expected_code,
):
    q, gen = question(), generator()
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    calls = []
    encode_json = json.dumps
    decode_json = json.loads

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, _url, *, json, headers):
            assert headers["Authorization"] == "Bearer unit-apivn-key"
            instruction = json["messages"][0]["content"]
            calls.append(instruction)
            schema = json["messages"][-1]["content"].split("\nJSON schema: ", 1)[1]
            properties = decode_json(schema)["properties"]["verdicts"]["items"]["properties"]
            if "explanation" in properties:
                result = {"verdicts": [{"candidate_id": 1, "explanation": "Unsupported aside remains."}]}
            elif "claims" in properties:
                result = {"verdicts": [{"candidate_id": 1, "claims": [{
                    "claim": "Answer justification", "status": claim_status,
                    "evidence_id": "E1" if claim_status == "CONTRADICTED" else "",
                    "quote": q.sources[0].evidence_quote if claim_status == "CONTRADICTED" else "",
                }]}]}
            else:
                result = {"verdicts": [verdict()]}
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
                "message": {"content": encode_json(result)}}]})

    monkeypatch.setattr(review.httpx, "AsyncClient", Client)
    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "apivn")
    assert len(calls) == expected_calls
    assert accepted == []
    assert diagnostics[0]["code"] == expected_code


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["gemini", "groq", "ninerouter"])
async def test_review_uses_same_provider_budget_semaphore_usage_and_safe_diagnostics(monkeypatch, provider):
    from app.services import generation_fallback
    q, gen = question(), generator()
    content = json.dumps({"verdicts": [verdict()]})
    body = ({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
             "usageMetadata": {"promptTokenCount": 101, "candidatesTokenCount": 51, "totalTokenCount": 152}}
            if provider == "gemini" else
            {"choices": [{"finish_reason": "stop", "message": {"content": content}}],
             "usage": {"prompt_tokens": 101, "completion_tokens": 51, "total_tokens": 152}})
    calls = install_transport(monkeypatch, body)
    reservations = []

    async def reserve(name, tokens):
        reservations.append((name, tokens))
        return [0, tokens]

    monkeypatch.setattr(generation_fallback, "reserve", reserve)
    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], provider)
    assert accepted == [q] and diagnostics == []
    assert reservations[0][0] == provider and reservations[0][1] > 0
    assert gen.last_provider_call_count == 1
    assert len(calls) == 2
    assert gen.provider_semaphore._value == 1
    event = gen.last_provider_events[0]
    assert event["purpose"] == "semantic_review"
    assert (event["prompt_tokens"], event["completion_tokens"], event["total_tokens"]) == (101, 51, 152)
    assert "secret" not in json.dumps(event)
    assert "SECRET_TEACHER_EXPLANATION" not in json.dumps(event)


@pytest.mark.asyncio
@pytest.mark.parametrize("status, body, code", [
    (429, {"error": {"message": "minute rate limit"}}, "SEMANTIC_REVIEW_RATE_LIMIT"),
    (429, {"error": {"message": "tokens per day exhausted"}}, "SEMANTIC_REVIEW_QUOTA_EXHAUSTED"),
    (401, {"error": {"message": "secret raw provider message"}}, "SEMANTIC_REVIEW_UNAVAILABLE"),
    (503, {"error": {"message": "secret raw provider message"}}, "SEMANTIC_REVIEW_PROVIDER_ERROR"),
])
async def test_transport_failure_never_accepts_unreviewed_questions_or_retries(monkeypatch, status, body, code):
    q, gen = question(), generator()
    calls = install_transport(monkeypatch, body, status)
    with pytest.raises(GenerationError) as caught:
        await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert caught.value.code == code
    assert "secret" not in str(caught.value)
    assert len(calls) == 2 and gen.last_provider_call_count == 1
    assert gen.last_provider_events[0]["purpose"] == "semantic_review"


@pytest.mark.asyncio
@pytest.mark.parametrize("recovers", [True, False])
async def test_gemini_review_retries_503_with_bounded_backoff(monkeypatch, recovers):
    q, gen = question(), generator()
    gen.api_key = "unit-gemini"
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps({"verdicts": [verdict()]})}]}}]}
    calls = install_transport(monkeypatch, body)
    success = review.httpx.AsyncClient.post

    async def post(client, url, *, json, headers):
        response = await success(client, url, json=json, headers=headers)
        return response if recovers and gen.last_provider_call_count == 3 else httpx.Response(503)

    waits = []
    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(review.httpx.AsyncClient, "post", post)
    monkeypatch.setattr(review.asyncio, "sleep", sleep)
    if recovers:
        assert await review.verify_candidates(gen, [q], [slot_for(q)], "gemini") == ([q], [])
    else:
        with pytest.raises(GenerationError, match="Provider") as caught:
            await review.verify_candidates(gen, [q], [slot_for(q)], "gemini")
        assert caught.value.code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
    assert waits == [2, 8]
    assert len([call for call in calls if "payload" in call]) == 3
    assert [event["http_status"] for event in gen.last_provider_events] == [503, 503, 200 if recovers else 503]


@pytest.mark.asyncio
async def test_timeout_is_bounded_and_releases_semaphore(monkeypatch):
    q, gen = question(), generator()
    monkeypatch.setattr(settings, "NINEROUTER_WALL_TIMEOUT_SECONDS", 0.01)
    install_transport(monkeypatch, {}, delay=10)
    with pytest.raises(GenerationError) as caught:
        await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert caught.value.code == "SEMANTIC_REVIEW_UNAVAILABLE"
    assert gen.provider_semaphore._value == 1
    assert gen.last_provider_events[0]["purpose"] == "semantic_review"


@pytest.mark.asyncio
async def test_task_cancellation_propagates_without_acceptance(monkeypatch):
    q, gen = question(), generator()
    install_transport(monkeypatch, {}, error=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert gen.provider_semaphore._value == 1


@pytest.mark.asyncio
async def test_malformed_response_rejects_with_safe_codes_only(monkeypatch):
    q, gen = question(), generator()
    install_transport(monkeypatch, {"choices": [{"finish_reason": "stop", "message": {"content": "RAW_SECRET"}}]})
    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "ninerouter")
    assert accepted == []
    assert diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"
    assert "RAW_SECRET" not in json.dumps(gen.last_provider_events)


@pytest.mark.asyncio
async def test_actual_judge_payload_warns_against_turning_a_benefit_into_personal_necessity(monkeypatch):
    q = question(kind="TRUE_FALSE", bloom="Apply", ability="kha")
    q.stem = ("Một nhóm xử lý hồ sơ không sử dụng bảng kiểm. Vì vậy nhóm này nhất định không thể "
              "phát hiện bất kỳ thiếu sót nào trong hồ sơ.")
    quote = "Bảng kiểm giúp nhân viên phát hiện thiếu sót trong hồ sơ."
    q.sources[0].evidence_quote = quote
    q.sources[0].evidence_end = len(quote)
    body = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"verdicts": [
        verdict(kind="TRUE_FALSE", statement_truth="UNKNOWN", actual_bloom="Apply", grounded=False),
    ]})}}]}
    calls = install_transport(monkeypatch, body)
    accepted, diagnostics = await review.verify_candidates(generator(), [q], [slot_for(q)], "ninerouter")
    request = calls[1]["payload"]
    system = request["messages"][0]["content"]
    assert "does not by itself establish that explicit study or use of X is necessary" in system
    assert "Require an explicit sourced necessity rule and printed case evidence for its premises" in system
    blind_data = json.loads(request["messages"][-1]["content"].split("\nJSON schema:", 1)[0])
    assert blind_data["evidence"][0]["quote"] == quote
    assert "answer_text" not in blind_data["candidates"][0]
    assert "bloom_level" not in blind_data["candidates"][0]
    assert accepted == [] and diagnostics[0]["code"] == "SEMANTIC_UNSUPPORTED_ANSWER"
    # The mocked UNKNOWN exercises payload delivery and fail-closed comparison,
    # not the provider's ability to recognize this inference on its own.


def test_oversized_review_is_rejected_without_cutting_facts(monkeypatch):
    q = question()
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 1)
    with pytest.raises(GenerationError) as caught:
        review.build_review_payload([q], "ninerouter")
    assert caught.value.code == "GENERATION_BUDGET_TOO_LARGE"


def test_unknown_provider_fails_closed():
    with pytest.raises(GenerationError) as caught:
        review.build_review_payload([question()], "unconfigured")
    assert caught.value.code == "SEMANTIC_REVIEW_UNAVAILABLE"


def test_gemini_review_uses_simple_wire_schema_but_keeps_strict_local_limits():
    payload, _ = review.build_review_payload([question(), question(2, "TRUE_FALSE")], "gemini", "test-model")
    wire = payload["generationConfig"]["responseSchema"]
    def keys(value):
        if isinstance(value, dict):
            return set(value) | set().union(*(keys(v) for v in value.values()))
        if isinstance(value, list):
            return set().union(*(keys(v) for v in value))
        return set()
    assert not ({"minimum", "maximum", "minItems", "maxItems"} & keys(wire))
    assert review.REVIEW_SCHEMA["properties"]["verdicts"]["maxItems"] == 50
    bad = verdict(option_verdicts=["CORRECT"] + ["INCORRECT"] * 4)
    accepted, diagnostics = review.review_verdicts({"verdicts": [bad]}, [question()], [slot_for(question())])
    assert accepted == []
    assert diagnostics[0]["code"] == "SEMANTIC_REVIEW_INVALID_VERDICT"


@pytest.mark.asyncio
async def test_apivn_claim_review_splits_before_oversized_thinking_call(monkeypatch):
    monkeypatch.setattr(settings,"APIVN_API_KEY","unit-apivn-secret")
    monkeypatch.setattr(settings,"APIVN_GENERATION_TPM_BUDGET",100000)
    requests=[]
    async def post(self,url,**kwargs):
        payload=kwargs["json"]
        data=json.loads(payload["messages"][-1]["content"].split("\nJSON schema: ",1)[0])
        requests.append(len(data["candidates"]))
        assert len(data["candidates"])<=5
        verdicts=[{"candidate_id":c["candidate_id"],"claims":[{"claim":"Supported key","status":"SUPPORTED","evidence_id":c["evidence_ids"][0],"quote":data["evidence"][0]["quote"]}]} for c in data["candidates"]]
        return httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdicts":verdicts})}}]},request=httpx.Request("POST",url))
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    generator=LLMGenerator();candidates=[question(slot=i) for i in range(1,12)]
    accepted,diagnostics=await review.verify_candidates(generator,candidates,[slot_for(q) for q in candidates],"apivn",claims=True)
    assert len(accepted)==11 and not diagnostics
    assert sum(requests)==11 and max(requests)<=5


@pytest.mark.parametrize("explanation",["Chỉ phương án đầu đúng vì đáp ứng điều kiện.","Phương án thứ nhất là đúng.","Đáp án 1 là đúng.","The first option is correct."])
def test_explicit_ordinal_key_conflict_is_rejected_before_provider(explanation):
    q=question().model_copy(update={"explanation":explanation})
    assert review._precheck_candidates([q])==([q],[])
    wrong=q.model_copy(update={"options":[q.options[1],q.options[2],q.options[0],q.options[3]]})
    accepted,diagnostics=review._precheck_candidates([wrong])
    assert not accepted and diagnostics==[{"code":"EXPLICIT_ANSWER_KEY_CONFLICT","slot_index":q.slot_index}]


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario",["success","stop","cancel"])
async def test_claim_batches_overlap_but_remain_bounded_and_fail_closed(monkeypatch,scenario):
    monkeypatch.setattr(settings,"APIVN_API_KEY","unit-apivn-secret")
    monkeypatch.setattr(settings,"APIVN_GENERATION_TPM_BUDGET",100000)
    monkeypatch.setattr(settings,"APIVN_GENERATION_CONCURRENCY",2)
    barrier=asyncio.Event();release=asyncio.Event();active=peak=0;calls=[]
    async def post(self,url,**kwargs):
        nonlocal active,peak
        data=json.loads(kwargs["json"]["messages"][-1]["content"].split("\nJSON schema: ",1)[0])
        indices=[c["stem"] for c in data["candidates"]]
        group=int(indices[0].split("|")[0])
        calls.append((group,len(indices)));active+=1;peak=max(peak,active)
        if active==2:barrier.set()
        try:
            await barrier.wait()
            if scenario=="cancel":await release.wait()
            if scenario=="stop" and group==1:
                return httpx.Response(401,json={"error":{"message":"unauthorized"}},request=httpx.Request("POST",url))
            await asyncio.sleep(.01)
            rows=[{"candidate_id":c["candidate_id"],"claims":[{"claim":"Supported key","status":"SUPPORTED","evidence_id":c["evidence_ids"][0],"quote":data["evidence"][0]["quote"]}]} for c in data["candidates"]]
            return httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdicts":rows})}}]},request=httpx.Request("POST",url))
        finally:active-=1
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    generator=LLMGenerator();candidates=[question(slot=i).model_copy(update={"stem":str(i)+"|Khóa chính có vai trò gì?"}) for i in range(1,17)]
    task=asyncio.create_task(review.verify_candidates(generator,candidates,[slot_for(q) for q in candidates],"apivn",claims=True))
    try:
        await asyncio.wait_for(barrier.wait(),.5)
        if scenario=="cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert active==0 and len(calls)==2
        else:
            accepted,diagnostics=await asyncio.wait_for(task,2)
            assert peak==2
            if scenario=="success":
                assert len(accepted)==16 and not diagnostics
                assert generator.last_provider_call_count==4 and len(generator.last_provider_events)==4
            else:
                assert {q.slot_index for q in accepted}==set(range(6,11))
                assert generator.last_stop_error.code=="SEMANTIC_REVIEW_UNAVAILABLE"
                assert len(calls)==2
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
