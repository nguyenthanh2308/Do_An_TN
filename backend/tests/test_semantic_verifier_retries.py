"""APIVN retries malformed judge verdicts without writing new questions."""
import asyncio
import json

import httpx
import pytest

from app.core.config import settings
from app.services import semantic_verifier as review
from app.services.llm_generator import GenerationError
from test_semantic_verifier import fake_provider_settings, generator, question, slot_for, verdict


@pytest.fixture
def apivn_judge(monkeypatch):
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")

    def install(responses):
        calls = []
        pending = iter(responses)

        class Client:
            def __init__(self, **_):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def post(self, url, *, json, headers):
                text = json["messages"][-1]["content"].split("\nJSON schema:", 1)[0]
                calls.append(decode(text))
                rows = next(pending)
                if callable(rows):
                    rows = rows(calls[-1])
                content = encode({"verdicts": rows})
                return httpx.Response(200, json={"choices": [
                    {"finish_reason": "stop", "message": {"content": content}},
                ]})

        decode, encode = json.loads, json.dumps
        monkeypatch.setattr(review.httpx, "AsyncClient", Client)
        return calls

    return install


@pytest.mark.asyncio
@pytest.mark.parametrize("include_other_slot", [True, False])
async def test_split_review_drops_alternative_to_first_winner(apivn_judge, monkeypatch, include_other_slot):
    first, alternative, other = question(1), question(1), question(2)
    alternative.stem = "Qualifying alternative for the first slot?"
    other.stem = "The separate question in the second slot?"
    candidates = [first, alternative] + ([other] if include_other_slot else [])
    original = review.build_review_payload

    def bounded(batch, *args, **kwargs):
        if len(batch) > 1 and batch[0] is first:
            raise GenerationError("GENERATION_BUDGET_TOO_LARGE", "Synthetic review budget")
        return original(batch, *args, **kwargs)

    def tail_verdicts(data):
        rows = [verdict(1)]
        if len(data["candidates"]) > 1:
            rows.append(verdict(2, duplicate_of_candidate_id=1))
        return rows

    calls = apivn_judge([[verdict(1)], tail_verdicts])
    monkeypatch.setattr(review, "build_review_payload", bounded)

    accepted, diagnostics = await review.verify_candidates(
        generator(), candidates, [slot_for(first), slot_for(other)], "apivn")

    assert accepted == ([first, other] if include_other_slot else [first])
    assert diagnostics == []
    assert [[item["stem"] for item in call["candidates"]] for call in calls] == (
        [[first.stem], [other.stem]] if include_other_slot else [[first.stem]])


@pytest.mark.asyncio
@pytest.mark.parametrize("retry_row,expected", [
    (verdict(), [1, 2]),
    (verdict(duplicate_of_prior_index=1), [1]),
    (None, [1]),
])
async def test_apivn_retries_only_unresolved_blind_rows(apivn_judge, retry_row, expected):
    first, second = question(1), question(2)
    second.stem = "Một khóa chính thực hiện nhiệm vụ nào đối với một hàng?"
    calls = apivn_judge([[verdict(1)], [retry_row] if retry_row else []])

    accepted, diagnostics = await review.verify_candidates(
        generator(), [first, second], [slot_for(first), slot_for(second)], "apivn")

    assert [q.slot_index for q in accepted] == expected
    assert len(calls) == 2
    assert [item["stem"] for item in calls[1]["candidates"]] == [second.stem]
    assert calls[1]["prior_stems"] == [{"prior_index": 1, "stem": first.stem}]
    assert [d["code"] for d in diagnostics] == (
        [] if expected == [1, 2] else
        ["SEMANTIC_DUPLICATE_KNOWLEDGE"] if retry_row else ["SEMANTIC_REVIEW_INVALID_VERDICT"])


@pytest.mark.asyncio
@pytest.mark.parametrize("recovers", [True, False])
async def test_apivn_retries_malformed_claim_only_without_rewrite(apivn_judge, monkeypatch, recovers):
    first, second = question(1), question(2)
    second.explanation = "Khóa chính xác định duy nhất một hàng trong bảng."
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)

    def supported(candidate_id, evidence_id="E1"):
        return {"candidate_id": candidate_id, "claims": [{
            "claim": "Khóa chính xác định hàng", "status": "SUPPORTED",
            "evidence_id": evidence_id, "quote": second.sources[0].evidence_quote,
        }]}

    calls = apivn_judge([
        [verdict(1), verdict(2)],
        [supported(1), supported(2, "E99")],
        [supported(1)] if recovers else [],
    ])
    gen = generator()

    accepted, diagnostics = await review.verify_candidates(
        gen, [first, second], [slot_for(first), slot_for(second)], "apivn")

    assert [q.slot_index for q in accepted] == ([1, 2] if recovers else [1])
    assert [d["code"] for d in diagnostics] == ([] if recovers else ["SEMANTIC_CLAIM_INVALID_VERDICT"])
    assert [event["review_stage"] for event in gen.last_provider_events] == ["blind_answer", "claims", "claims"]
    assert gen.last_provider_events[0]["validation_rejections"] == []
    assert [d["code"] for d in gen.last_provider_events[1]["validation_rejections"]] == [
        "SEMANTIC_CLAIM_INVALID_VERDICT"]
    assert [item["explanation"] for item in calls[-1]["candidates"]] == [second.explanation]


@pytest.mark.asyncio
@pytest.mark.parametrize("actual_bloom,expected", [
    ("Apply", "SEMANTIC_BLOOM_MISMATCH"),
    ("Remember", "SEMANTIC_CLAIM_CONTRADICTED"),
])
async def test_apivn_blind_retry_keeps_bloom_and_claim_gates(apivn_judge, monkeypatch, actual_bloom, expected):
    q = question()
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)
    responses = [[], [verdict(actual_bloom=actual_bloom)]]
    if actual_bloom == "Remember":
        responses.append([{"candidate_id": 1, "claims": [{
            "claim": "Đáp án mâu thuẫn với quy tắc", "status": "CONTRADICTED",
            "evidence_id": "E1", "quote": q.sources[0].evidence_quote,
        }]}])
    calls = apivn_judge(responses)

    accepted, diagnostics = await review.verify_candidates(generator(), [q], [slot_for(q)], "apivn")

    assert accepted == []
    assert [item["code"] for item in diagnostics] == [expected]
    assert len(calls) == len(responses)


@pytest.mark.asyncio
async def test_apivn_exhausted_claim_wall_timeout_rejects_only_candidate(apivn_judge, monkeypatch):
    q = question()
    gen = generator()
    apivn_judge([])
    monkeypatch.setitem(settings.__dict__, "APIVN_WALL_TIMEOUT_SECONDS", .01)

    async def wait_forever(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(review.httpx.AsyncClient, "post", wait_forever)
    accepted, diagnostics = await asyncio.wait_for(review.verify_candidates(
        gen, [q], [slot_for(q)], "apivn", claims=True, unavailable_attempt=1), timeout=.5)

    assert accepted == []
    assert diagnostics == [{"code": "SEMANTIC_CLAIM_TIMEOUT", "slot_index": 1}]
    assert gen.last_provider_call_count == 1
    assert gen.last_provider_events[-1]["error_code"] == "NETWORK_TIMEOUT"
