"""Rejected drafts stay available for bounded repair without extra judge calls."""
import json
import re

import pytest

from app.services import semantic_verifier as review
from test_semantic_verifier import fake_provider_settings, generator, question, slot_for, verdict
from test_semantic_verifier_retries import apivn_judge


@pytest.mark.asyncio
async def test_blind_rejection_retains_json_safe_draft_without_extra_calls(apivn_judge):
    q, gen = question(bloom="Apply", ability="kha"), generator()
    calls = apivn_judge([[verdict(actual_bloom="Remember")]])

    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "apivn")

    assert accepted == []
    assert diagnostics[0]["code"] == "SEMANTIC_BLOOM_MISMATCH"
    record, = gen.last_semantic_rejections
    assert re.fullmatch(r"[0-9a-f]{20}", record["trace_id"])
    assert record["slot_index"] == 1
    assert record["code"] == "SEMANTIC_BLOOM_MISMATCH"
    assert record["actual_bloom"] == "Remember"
    assert record["question"] == q.model_dump(mode="json")
    assert record["verdict"] == {
        "grounded": True, "self_contained": True, "citations_relevant": True,
        "actual_bloom": "Remember",
        "option_verdicts": ["CORRECT", "INCORRECT", "INCORRECT", "INCORRECT"],
        "statement_truth": "NOT_APPLICABLE",
    }
    json.dumps(record)
    assert q.stem not in json.dumps(gen.last_provider_events)
    assert q.explanation not in json.dumps(gen.last_provider_events)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_trace_keeps_last_two_distinct_drafts_per_slot(apivn_judge):
    first = question(bloom="Apply", ability="kha")
    second = first.model_copy(update={"stem": "Second attempted question?"})
    third = first.model_copy(update={"stem": "Third attempted question?"})
    other = question(2, bloom="Apply", ability="kha")
    gen = generator()
    calls = apivn_judge([
        [verdict(actual_bloom="Remember")],
        [verdict(1, actual_bloom="Remember"), verdict(2, actual_bloom="Remember")],
        [verdict(actual_bloom="Understand")],
        [verdict(actual_bloom="Remember")],
    ])

    await review.verify_candidates(gen, [first], [slot_for(first)], "apivn")
    initial_id = gen.last_semantic_rejections[0]["trace_id"]
    await review.verify_candidates(gen, [second, other], [slot_for(second), slot_for(other)], "apivn")
    await review.verify_candidates(gen, [first.model_copy(deep=True)], [slot_for(first)], "apivn")
    repeated = [item for item in gen.last_semantic_rejections if item["trace_id"] == initial_id]
    assert len(repeated) == 1
    assert repeated[0]["actual_bloom"] == "Understand"
    await review.verify_candidates(gen, [third], [slot_for(third)], "apivn")

    records = gen.last_semantic_rejections
    assert [item["question"]["stem"] for item in records if item["slot_index"] == 1] == [
        first.stem, "Third attempted question?"]
    assert [item["question"]["stem"] for item in records if item["slot_index"] == 2] == [other.stem]
    assert len(calls) == 4


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["malformed", "duplicate", "unknown_bloom", "relabel", "skipped_alternative"])
async def test_trace_ignores_invalid_or_unused_verdicts(apivn_judge, case):
    q, gen = question(bloom="Apply", ability="kha"), generator()
    candidates = [q]
    if case == "malformed":
        row = verdict(actual_bloom="Remember")
        del row["grounded"]
        responses = [[row], [row]]
    elif case == "duplicate":
        rows = [verdict(actual_bloom="Remember"), verdict(actual_bloom="Understand")]
        responses = [rows, rows]
    elif case == "unknown_bloom":
        responses = [[verdict(actual_bloom="UNKNOWN")]]
    elif case == "relabel":
        responses = [[verdict(actual_bloom="Analyze")]]
    else:
        candidates.append(q.model_copy(update={"stem": "Unused alternative question?"}))
        responses = [[verdict(1, actual_bloom="Apply"), verdict(2, actual_bloom="Remember")]]
    calls = apivn_judge(responses)

    accepted, diagnostics = await review.verify_candidates(gen, candidates, [slot_for(q)], "apivn")

    assert getattr(gen, "last_semantic_rejections", []) == []
    assert "rejected_candidate_trace_ids" not in json.dumps(gen.last_provider_events)
    assert len(calls) == len(responses)
    assert len(accepted) == (1 if case in {"relabel", "skipped_alternative"} else 0)
    assert [item["code"] for item in diagnostics] == (
        ["SEMANTIC_REVIEW_INVALID_VERDICT"] if case in {"malformed", "duplicate"} else
        ["SEMANTIC_BLOOM_MISMATCH"] if case == "unknown_bloom" else
        ["SEMANTIC_BLOOM_RELABELLED"] if case == "relabel" else [])


@pytest.mark.asyncio
async def test_trace_retains_grounding_failures_for_audit_without_treating_them_as_bloom(apivn_judge):
    q, gen = question(bloom="Apply", ability="kha"), generator()
    calls = apivn_judge([[verdict(grounded=False, actual_bloom="UNKNOWN")]])

    accepted, diagnostics = await review.verify_candidates(gen, [q], [slot_for(q)], "apivn")

    assert accepted == []
    assert diagnostics[0]["code"] == "SEMANTIC_UNSUPPORTED_ANSWER"
    record, = gen.last_semantic_rejections
    assert record["code"] == "SEMANTIC_UNSUPPORTED_ANSWER"
    assert record["verdict"]["grounded"] is False
    assert record["actual_bloom"] == "UNKNOWN"
    assert gen.last_provider_events[0]["rejected_candidate_trace_ids"] == [record["trace_id"]]
    assert len(calls) == 1
