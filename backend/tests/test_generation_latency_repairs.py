"""Recovery must spend alternatives on content failures, not transport shape errors."""
import json
import pytest

from app.core.config import settings
from app.services.llm_generator import LLMGenerator
from test_generation_semantic_gate import (
    chunk, slot, mcq, verdict, is_review, review_data, transport,
    isolated_semantic_settings,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,expected_alternatives", [("schema", 1), ("wrong_answer", 2)])
async def test_apivn_repair_uses_alternatives_only_for_content_failure(
    monkeypatch, failure, expected_alternatives,
):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 100000)
    generation_requests = []

    def respond(purpose, payload, call):
        if purpose == "review":
            return {"verdicts": [verdict()]}
        data = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:")[0])
        generation_requests.append(data)
        if len(generation_requests) == 1:
            return {"questions": [{"slot_index": 1}]} if failure == "schema" else {"questions": [mcq(wrong=True)]}
        return {"questions": [mcq()]}

    calls = transport(monkeypatch, respond)
    result = await LLMGenerator(use_mock=False).generate_questions([slot()], [chunk()])
    assert [q.slot_index for q in result.questions] == [1]
    assert len(generation_requests) == 2
    assert generation_requests[1]["candidates_per_slot"] == expected_alternatives
    assert len(calls) == (3 if failure == "schema" else 4)


@pytest.mark.asyncio
async def test_english_response_is_repaired_before_spending_a_review(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    drafts = []

    def respond(purpose, payload, call):
        if purpose == "review":
            assert review_data(payload)["candidates"][0]["stem"] == mcq()["stem"]
            return {"verdicts": [verdict()]}
        data=json.loads(payload["messages"][-1]["content"].split("\nJSON schema:")[0])
        drafts.append(data)
        item = mcq()
        if len(drafts) == 1:
            item["stem"] = "In a relational database, what is the purpose of a primary key?"
        return {"questions": [item]}

    calls=transport(monkeypatch, respond)
    generator=LLMGenerator(use_mock=False)
    result=await generator.generate_questions([slot()], [chunk()], language="vi")
    assert result.questions[0].stem == mcq()["stem"]
    assert len(calls) == 3
    assert len(drafts) == 2
    assert drafts[1]["candidates_per_slot"] == 1
    assert any(item["code"] == "QUESTION_LANGUAGE_MISMATCH" for item in generator.last_diagnostics)


@pytest.mark.asyncio
@pytest.mark.parametrize("recover", [True, False])
async def test_apivn_wall_deadline_cancels_hanging_requests_and_bounds_retries(monkeypatch, recover):
    import asyncio
    import httpx
    from app.services import generation_fallback as fallback
    from app.services.llm_generator import GenerationError
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "APIVN_WALL_TIMEOUT_SECONDS", .01)
    monkeypatch.setattr(settings, "APIVN_REQUEST_ATTEMPTS", 2)
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", False)
    attempts=[]
    cancelled=[]
    async def no_delay(_): pass
    async def post(self, url, *, json, headers):
        attempts.append(1)
        if len(attempts)==1 or not recover:
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(1)
        from test_generation_semantic_gate import provider_response
        return provider_response(json, {"questions":[mcq()]})
    monkeypatch.setattr(fallback.asyncio, "sleep", no_delay)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    generator=LLMGenerator(use_mock=False)
    if recover:
        result=await asyncio.wait_for(generator.generate_questions([slot()],[chunk()]),timeout=1.5)
        assert len(result.questions)==1
        assert len(cancelled)==1
    else:
        with pytest.raises(GenerationError) as caught:
            await asyncio.wait_for(generator.generate_questions([slot()],[chunk()]),timeout=1.5)
        assert caught.value.code=="NETWORK_ERROR"
        assert len(cancelled)==2
    assert len(attempts)==2
    assert generator.last_provider_events[0]["error_code"]=="NETWORK_TIMEOUT"
