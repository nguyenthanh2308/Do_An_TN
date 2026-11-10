"""Token budgeting must retain planned citations and accepted slot order."""

import json
import uuid

import pytest

from app.core.config import settings
from app.services import generation_fallback
from app.services.llm_generator import GenerationError, LLMGenerator


def _planned(count):
    chunk_id = uuid.uuid4()
    slots = [
        {"slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh",
         "allowed_bloom_levels": ["Remember", "Understand"],
         "preferred_evidence_ids": [f"E{index}"], "supporting_evidence_ids": [f"E{index}"]}
        for index in range(1, count + 1)
    ]
    catalog = {f"E{index}": {"chunk_id": chunk_id,
                             "evidence_quote": f"Quy tắc số {index} xác định một vai trò riêng trong hệ thống.",
                             "evidence_start": 0, "evidence_end": 57}
               for index in range(1, count + 1)}
    return slots, catalog


def test_missing_planned_evidence_fails_instead_of_switching_source():
    slots, catalog = _planned(2)
    del catalog["E2"]
    with pytest.raises(GenerationError) as error:
        generation_fallback.compact_payload(None, slots, catalog, [], provider="ninerouter")
    assert error.value.code == "PREFERRED_EVIDENCE_MISSING"


def test_prompt_contains_only_planned_premises_not_adjacent_fact():
    slots, catalog = _planned(2)
    payload, scoped_catalog, _ = generation_fallback.compact_payload(
        None, slots[:1], catalog, [], provider="ninerouter")
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert {item["evidence_id"] for item in request["evidence"]} == {"E1"}
    assert set(scoped_catalog) == {"E1"}


def test_small_closed_batch_reserves_less_output_than_full_five_slot_batch():
    slots, catalog = _planned(5)
    small, small_catalog, small_bound = generation_fallback.compact_payload(
        None, slots[:1], catalog, [], provider="ninerouter")
    large, _, large_bound = generation_fallback.compact_payload(
        None, slots, catalog, [], provider="ninerouter")
    assert small["max_tokens"] == min(settings.NINEROUTER_MAX_COMPLETION_TOKENS, 1568)
    assert large["max_tokens"] == settings.NINEROUTER_MAX_COMPLETION_TOKENS
    assert small_bound < large_bound
    request = json.loads(small["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert {item["evidence_id"] for item in request["evidence"]} == {"E1"}
    assert set(small_catalog) == {"E1"}


def test_truncated_output_can_request_full_cap_on_bounded_repair():
    slots, catalog = _planned(1)
    normal = generation_fallback.compact_payload(
        None, slots, catalog, [], provider="ninerouter")[0]
    retry = generation_fallback.compact_payload(
        None, slots, catalog, [], provider="ninerouter",
        force_full_completion=True)[0]
    assert normal["max_tokens"] < retry["max_tokens"]
    assert retry["max_tokens"] == settings.NINEROUTER_MAX_COMPLETION_TOKENS


def test_repair_drops_optional_hints_before_exceeding_budget(monkeypatch):
    slots, catalog = _planned(1)
    generator = LLMGenerator(use_mock=True)
    base_bound = generation_fallback.compact_payload(
        generator, slots, catalog, [], provider="ninerouter")[2]
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", base_bound + 10)
    hints = [{"slot_index": 1, "instruction": "Kiểm tra lại đáp án. " * 100}]
    payload, scoped, tokens, candidate_count = generation_fallback.fit_repair_payload(
        generator, slots, catalog, [], "ninerouter", hints, 2)
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert candidate_count == 1
    assert request["repair_feedback"] == []
    assert set(scoped) == {"E1"} and tokens <= base_bound + 10
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", base_bound - 1)
    with pytest.raises(GenerationError) as error:
        generation_fallback.fit_repair_payload(generator, slots, catalog, [],
                                               "ninerouter", hints, 2)
    assert error.value.code == "GENERATION_BUDGET_TOO_LARGE"


def test_oversized_batch_splits_into_largest_fitting_groups(monkeypatch):
    slots, catalog = _planned(5)
    generator = LLMGenerator(use_mock=True)
    one_bound = generation_fallback.compact_payload(generator, slots[:1], catalog, [], provider="ninerouter")[2]
    two_bound = generation_fallback.compact_payload(generator, slots[:2], catalog, [], provider="ninerouter")[2]
    three_bound = generation_fallback.compact_payload(generator, slots[:3], catalog, [], provider="ninerouter")[2]
    assert one_bound < two_bound < three_bound
    monkeypatch.setattr(settings, "NINEROUTER_GENERATION_TPM_BUDGET", two_bound)
    groups = generation_fallback.fit_groups_to_token_budget(
        generator, [slots], catalog, [], "ninerouter")
    assert [[slot["slot_index"] for slot in group] for group in groups] == [[1, 2], [3], [4, 5]]
    for group in groups:
        _, scoped_catalog, bound = generation_fallback.compact_payload(
            generator, group, catalog, [], provider="ninerouter")
        assert bound <= two_bound
        assert {f"E{slot['slot_index']}" for slot in group} <= set(scoped_catalog)
