"""A frame-free APIVN application item must still pass both review stages."""

import json

import pytest

from app.core.config import settings
from app.services.llm_generator import GenerationError, LLMGenerator
from test_generation_semantic_gate import (
    chunk, isolated_semantic_settings, mcq, review_data, slot, transport, verdict,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rejection,review_stages",
    [
        (None, ["blind_answer", "claims"]),
        ("SEMANTIC_WRONG_ANSWER", ["blind_answer"]),
        ("SEMANTIC_CLAIM_CONTRADICTED", ["blind_answer", "claims"]),
    ],
)
async def test_frame_free_application_requires_blind_and_claim_review(monkeypatch, rejection, review_stages):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", True)

    source = chunk(
        "Tồn tại xã hội quyết định ý thức xã hội, đồng thời ý thức xã hội có tính độc lập tương đối "
        "và tác động trở lại tồn tại xã hội."
    )
    request_slot = {**slot(), "ability_level": "kha", "allowed_bloom_levels": ["Apply", "Analyze"],
                    "exam_profile": "THEORY"}
    candidate = {
        "slot_index": 1, "bloom_level": "Analyze",
        "stem": ("Ở huyện ven biển An Hòa, nhà máy chế biến mở cửa đã làm thanh niên chuyển sang học nghề "
                 "công nghiệp. Một số gia đình vẫn duy trì tập quán cũ sau khi sinh kế đã thay đổi. "
                 "Cách giải thích nào phù hợp nhất với cả hai hiện tượng?"),
        "options": [
            "Điều kiện sản xuất định hướng quan niệm nghề nghiệp, còn đời sống tinh thần có độ trễ tương đối.",
            "Tập quán cũ quyết định hoàn toàn hướng mở rộng của nhà máy.",
            "Thay đổi sinh kế buộc tất cả gia đình từ bỏ tập quán ngay lập tức.",
            "Sự hình thành nghề mới và thay đổi tập quán không có quan hệ nào.",
        ],
        "correct_index": 1 if rejection == "SEMANTIC_WRONG_ANSWER" else 0,
        "explanation": ("Thay đổi trong tồn tại xã hội tác động đến ý thức xã hội; tính độc lập tương đối "
                        "giải thích sự lưu giữ tập quán."),
        "sources": [{"evidence_id": "C1S1"}],
    }

    def respond(purpose, payload, _call):
        if purpose == "generation":
            return {"questions": [candidate]}
        review = review_data(payload)
        assert review["evidence"] == [{"evidence_id": "E1", "quote": source.content}]
        item = review["candidates"][0]
        if "explanation" not in item:
            assert "answer" not in item
            return {"verdicts": [verdict(bloom="Analyze")]}
        return {"verdicts": [{"candidate_id": 1, "claims": [{
            "claim": "Tồn tại xã hội quyết định ý thức xã hội.",
            "status": "CONTRADICTED" if rejection == "SEMANTIC_CLAIM_CONTRADICTED" else "SUPPORTED",
            "quote": source.content, "evidence_id": "E1",
        }]}]}

    calls = transport(monkeypatch, respond)
    generator = LLMGenerator(use_mock=False)
    if rejection:
        with pytest.raises(GenerationError) as error:
            await generator.generate_questions([request_slot], [source], defer_semantic_repair=True)
        assert error.value.code == "NO_VALID_QUESTIONS"
        assert any(item["code"] == rejection for item in generator.last_diagnostics)
    else:
        result = await generator.generate_questions([request_slot], [source], defer_semantic_repair=True)
        assert [question.slot_index for question in result.questions] == [1]
        assert result.questions[0].sources[0].evidence_quote == source.content

    assert len(calls) == 1 + len(review_stages)
    assert [item["review_stage"] for item in generator.last_provider_events if item["purpose"] == "semantic_review"] == review_stages


@pytest.mark.asyncio
async def test_apivn_repairs_two_semantic_failures_with_one_candidate_per_slot(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(settings, "GENERATION_REVIEW_PROVIDER", "same")
    monkeypatch.setattr(settings, "APIVN_API_KEY", "unit-apivn-key")
    monkeypatch.setattr(settings, "APIVN_BATCH_SIZE", 4)
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 100000)
    monkeypatch.setattr(settings, "GENERATION_CLAIM_REVIEW_ENABLED", False)
    batches = []

    def respond(purpose, payload, _call):
        if purpose == "review":
            assert len(review_data(payload)["candidates"]) == 2
            return {"verdicts": [verdict(1), verdict(2)]}
        data = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0])
        batches.append(data["candidates_per_slot"])
        wrong = len(batches) == 1
        return {"questions": [mcq(1, wrong=wrong), mcq(2, wrong=wrong, alternate=True)]}

    calls = transport(monkeypatch, respond)
    generator = LLMGenerator(use_mock=False)
    result = await generator.generate_questions([slot(1), slot(2)], [chunk()])

    assert [question.slot_index for question in result.questions] == [1, 2]
    assert batches == [1, 1]
    assert len(calls) == 4
    assert sum(item["code"] == "SEMANTIC_WRONG_ANSWER" for item in generator.last_diagnostics) == 2
