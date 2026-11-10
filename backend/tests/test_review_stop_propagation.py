"""A partial judge failure must stop later model work without losing reviewed peers."""
import pytest

from app.core.config import settings
from app.services import generation_fallback as fallback, semantic_verifier
from app.services.llm_generator import GenerationError, LLMGenerator
from test_generation_semantic_gate import chunk, mcq, slot, transport


@pytest.fixture(autouse=True)
def review_settings(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", False)
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "unit-router-secret")
    monkeypatch.setattr(settings, "NINEROUTER_BATCH_SIZE", 5)
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "GEMINI_GENERATION_TPM_BUDGET", 100000)
    fallback.BUDGETS.clear()


async def partial_judge(generator, candidates, _slots, _provider, existing_stems=None):
    generator.last_stop_error = GenerationError(
        "SEMANTIC_REVIEW_PROVIDER_ERROR", "Judge failed after reviewing the first candidate.")
    return candidates[:1], [
        {"code": "SEMANTIC_REVIEW_PROVIDER_ERROR", "slot_index": item.slot_index}
        for item in candidates[1:]
    ]


@pytest.mark.asyncio
async def test_split_judge_failure_stops_later_ninerouter_groups(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "ninerouter")
    monkeypatch.setattr(semantic_verifier, "verify_candidates", partial_judge)
    monkeypatch.setattr(fallback, "fit_groups_to_token_budget",
                        lambda _generator, _groups, _catalog, _stems, _provider:
                        [[slot(), slot(2)], [slot(3)]])
    source = chunk()
    generator = LLMGenerator(api_key="unit-gemini-secret")
    calls = transport(monkeypatch, lambda _purpose, _payload, _number: {
        "questions": [mcq(), mcq(2, alternate=True)]})

    output = await generator.generate_questions([slot(), slot(2), slot(3)], [source])

    assert [question.slot_index for question in output.questions] == [1]
    assert generator.last_stop_error.code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
    assert [call["purpose"] for call in calls] == ["generation"]
    assert [question.slot_index for question in generator._fallback_accepted.values()] == [1]


@pytest.mark.asyncio
async def test_split_judge_failure_stops_gemini_repair(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(semantic_verifier, "verify_candidates", partial_judge)
    source = chunk()
    generator = LLMGenerator(api_key="unit-gemini-secret")
    calls = transport(monkeypatch, lambda _purpose, _payload, _number: {
        "questions": [mcq(), mcq(2, alternate=True)]})

    output = await generator.generate_questions([slot(), slot(2)], [source])

    assert [question.slot_index for question in output.questions] == [1]
    assert generator.last_stop_error.code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
    assert [call["purpose"] for call in calls] == ["generation"]
    assert generator.last_repair_count == 0
    assert [question.slot_index for question in generator._primary_accepted.values()] == [1]
