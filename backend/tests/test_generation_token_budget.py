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


def test_apivn_theory_keeps_concept_questions_valid_in_mixed_bloom_batch():
    slots, catalog = _planned(3)
    for slot in slots:
        slot["exam_profile"] = "THEORY"
    slots[1].update(ability_level="kha", allowed_bloom_levels=["Apply", "Analyze"])
    slots[2].update(ability_level="gioi", allowed_bloom_levels=["Evaluate"])
    payload, _, _ = generation_fallback.compact_payload(None, slots, catalog, [], provider="apivn")
    prompt = payload["messages"][0]["content"]
    assert "For trung_binh, direct concept and explanation questions are valid" in prompt
    assert "For kha only" in prompt
    assert "NEVER ask a direct definition" not in prompt


def test_apivn_small_concept_batch_excludes_unneeded_higher_bloom_and_types():
    slots, catalog = _planned(2)
    payload, sources, _ = generation_fallback.compact_payload(None, slots, catalog, [], provider="apivn")
    prompt = payload["messages"][0]["content"]
    assert "Remember" in prompt
    assert "Evaluate" not in prompt
    assert "TRUE_FALSE" not in prompt
    assert set(sources) == {"E1", "E2"}


@pytest.mark.asyncio
async def test_apivn_reservation_avoids_unnecessary_wait_without_removing_output_margin(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(generation_fallback.tiktoken, "get_encoding", lambda _: SimpleNamespace(
        encode=lambda *_args, **_kwargs: [0] * 1500))
    payload = {"model": "deepseek-v4.1-flash", "max_tokens": 8192}
    old_bound = 16610
    new_bound = generation_fallback.apivn_reservation_tokens(payload, old_bound)
    assert new_bound == 8192 + 1875 + 256

    async def replay(bound):
        now = 0
        waits = []

        async def sleep(seconds):
            nonlocal now
            waits.append(seconds)
            now += seconds

        budget = generation_fallback.GenerationBudget(4, 30000, clock=lambda: now, sleep=sleep)
        for actual_tokens in (4600, 4700, 4800):
            reservation = await budget.reserve(actual_tokens)
            reservation[1] = actual_tokens
            now += 5
        await budget.reserve(bound)
        return sum(waits)

    assert await replay(old_bound) > 40
    assert await replay(new_bound) == 0


def test_apivn_neighbor_evidence_is_assigned_only_to_its_source_packet(monkeypatch):
    monkeypatch.setattr(settings, "APIVN_CONTEXT_NEIGHBORS", 2)
    slots, catalog = _planned(3)
    catalog["E3"]["chunk_id"] = uuid.uuid4()
    payload, scoped, _ = generation_fallback.compact_payload(
        None, [slots[0], slots[2]], catalog, [], provider="apivn")
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert set(scoped) == {"E1", "E2", "E3"}
    assert request["slots"][0]["supporting_evidence_ids"] == ["E1", "E2"]
    assert request["slots"][1]["supporting_evidence_ids"] == ["E3"]


def test_apivn_does_not_expand_a_fact_packet_with_study_objectives(monkeypatch):
    monkeypatch.setattr(settings, "APIVN_CONTEXT_NEIGHBORS", 2)
    slots, catalog = _planned(2)
    catalog["E2"]["evidence_quote"] = (
        "Nắm được nội dung cơ bản của qui luật quan hệ sản xuất phù hợp với lực lượng sản xuất.")
    payload, scoped, _ = generation_fallback.compact_payload(
        None, slots[:1], catalog, [], provider="apivn")
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert {item["evidence_id"] for item in request["evidence"]} == {"E1"}
    assert set(scoped) == {"E1"}


@pytest.mark.parametrize("invalid_sources", [
    [],
    [{"evidence_id": "unknown"}],
    [{"evidence_id": ["E2"]}],
    [{"evidence_quote": "Raw citation without a packet ID"}],
    [{"evidence_id": "E2"}, {"evidence_id": "E1"}],
])
def test_apivn_application_citations_reject_invalid_or_extra_packet_ids(invalid_sources):
    slots, catalog = _planned(2)
    for slot in slots:
        slot.update(exam_profile="THEORY", ability_level="kha", allowed_bloom_levels=["Apply", "Analyze"])
    catalog["E2"]["chunk_id"] = uuid.uuid4()
    payload, _, _ = generation_fallback.compact_payload(None, slots, catalog, [], provider="apivn")
    rows = {"questions": [
        {"slot_index": 1, "sources": [{"evidence_id": "E1"}]},
        {"slot_index": 2, "sources": invalid_sources},
        {"sources": [{"evidence_id": "E2"}]},
        {"slot_index": 2, "application_frame": [], "sources": [{"evidence_id": "E2"}]},
    ]}
    diagnostics = []
    output = generation_fallback._validate_application_citations(
        rows, slots, diagnostics, generation_fallback._prompt_slot_evidence(payload))
    assert output == {"questions": [
        {"slot_index": 1, "sources": [{"evidence_id": "E1"}]},
        {"slot_index": 2, "sources": [{"evidence_id": "E2"}]},
    ]}
    assert diagnostics == [
        {"code": "APPLICATION_RULE_NOT_GROUNDED", "slot_index": 2},
        {"code": "INVALID_SLOT_INDEX"},
    ]


def test_theory_apply_prompt_works_for_conceptual_sources():
    slots, catalog = _planned(1)
    slots[0].update(exam_profile="THEORY", ability_level="kha",
                    allowed_bloom_levels=["Apply", "Analyze"])
    payload, _, _ = generation_fallback.compact_payload(
        None, slots, catalog, [], provider="apivn")
    instruction = payload["messages"][0]["content"].casefold()
    assert "specific legal decision" not in instruction
    assert "trách nhiệm pháp lý" not in instruction
    assert "new concrete case" in instruction
    assert "causal" in instruction
    assert "application_frame" not in instruction
    schema = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[1])
    assert "application_frame" not in schema["properties"]["questions"]["items"]["properties"]


def test_application_citations_accept_sent_neighbor_but_reject_other_slot(monkeypatch):
    monkeypatch.setattr(settings, "APIVN_CONTEXT_NEIGHBORS", 2)
    slots, catalog = _planned(3)
    catalog["E3"]["chunk_id"] = uuid.uuid4()
    for slot in slots:
        slot.update(exam_profile="THEORY", ability_level="kha",
                    allowed_bloom_levels=["Apply", "Analyze"])
    active = [slots[0], slots[2]]
    payload, _, _ = generation_fallback.compact_payload(
        None, active, catalog, [], provider="apivn")
    packets = generation_fallback._prompt_slot_evidence(payload)
    assert packets == {1: {"E1", "E2"}, 3: {"E3"}}
    rows = {"questions": [
        {"slot_index": 1, "sources": [{"evidence_id": "E2"}]},
        {"slot_index": 3, "sources": [{"evidence_id": "E2"}]},
    ]}
    diagnostics = []
    validated = generation_fallback._validate_application_citations(rows, active, diagnostics, packets)
    assert validated == {"questions": [{"slot_index": 1, "sources": [{"evidence_id": "E2"}]}]}
    assert diagnostics == [{"code": "APPLICATION_RULE_NOT_GROUNDED", "slot_index": 3}]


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


@pytest.mark.asyncio
async def test_settled_token_reservation_wakes_waiter_without_waiting_full_minute(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    budget=generation_fallback.GenerationBudget(4,30000)
    first=await budget.reserve(14000)
    await budget.reserve(14000)
    monkeypatch.setitem(generation_fallback.BUDGETS,"apivn",budget)
    task=asyncio.create_task(budget.reserve(6000))
    await asyncio.sleep(.01)
    assert not task.done()
    response=SimpleNamespace(status_code=200,json=lambda:{"usage":{"total_tokens":1000}},headers={})
    generation_fallback.record_response(SimpleNamespace(last_provider_events=[]),"apivn","test",response,[],reservation=first)
    try:
        reservation=await asyncio.wait_for(task,.3)
        assert reservation[1]==6000
    finally:
        task.cancel()


@pytest.mark.asyncio
async def test_settlement_never_bypasses_rpm_or_cancellation(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    budget=generation_fallback.GenerationBudget(1,30000)
    first=await budget.reserve(14000)
    monkeypatch.setitem(generation_fallback.BUDGETS,"apivn",budget)
    task=asyncio.create_task(budget.reserve(1000))
    await asyncio.sleep(.01)
    response=SimpleNamespace(status_code=200,json=lambda:{"usage":{"total_tokens":100}},headers={})
    generation_fallback.record_response(SimpleNamespace(last_provider_events=[]),"apivn","test",response,[],reservation=first)
    await asyncio.sleep(.02)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):await task


def test_apivn_review_fits_estimated_tokens_without_dropping_evidence(monkeypatch):
    from types import SimpleNamespace
    from test_semantic_verifier import question
    from app.services.semantic_verifier import build_review_payload
    monkeypatch.setattr(settings,"APIVN_GENERATION_TPM_BUDGET",30000)
    monkeypatch.setattr(generation_fallback.tiktoken,"get_encoding",lambda _:SimpleNamespace(encode=lambda *_args,**_kwargs:[0]*4000))
    candidates=[]
    for index in range(1,9):
        q=question(slot=index)
        quote=("Quy tắc về điều kiện và giới hạn trách nhiệm phải được áp dụng đúng phạm vi. "*28)+str(index)
        source=q.sources[0].model_copy(update={"evidence_quote":quote,"evidence_end":len(quote)})
        candidates.append(q.model_copy(update={"sources":[source]}))
    payload,tokens=build_review_payload(candidates,"apivn")
    assert tokens==5000+256+settings.APIVN_MAX_COMPLETION_TOKENS
    data=json.loads(payload["messages"][-1]["content"].split("\nJSON schema: ",1)[0])
    assert len(data["candidates"])==8
    assert [e["quote"] for e in data["evidence"]]==[q.sources[0].evidence_quote for q in candidates]
    monkeypatch.setattr(settings,"APIVN_GENERATION_TPM_BUDGET",1000)
    with pytest.raises(GenerationError) as exc:build_review_payload(candidates,"apivn")
    assert exc.value.code=="GENERATION_BUDGET_TOO_LARGE"


def test_theory_gioi_prefers_competing_arguments_over_condition_lookup():
    from types import SimpleNamespace
    slots,catalog=_planned(1)
    slots[0].update(ability_level="gioi",allowed_bloom_levels=["Evaluate"],exam_profile="THEORY")
    payload,_,_=generation_fallback.compact_payload(SimpleNamespace(exam_profile="THEORY"),slots,catalog,[],provider="apivn")
    assert "two plausible rival arguments" in payload["messages"][0]["content"]
    assert "rather than only checking whether one listed condition is met" in payload["messages"][0]["content"]
