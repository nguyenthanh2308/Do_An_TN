"""Compact mixed MCQ/TRUE_FALSE uses trusted slots without legacy-answer fallthrough."""
import json
import uuid

import pytest

from app.services.generation_fallback import compact_payload, normalize_mcq_wire_output
from app.services.llm_generator import LLMGenerator


def _slots():
    return [
        {"slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "trung_binh",
         "allowed_bloom_levels": ["Remember", "Understand"], "exam_profile": "THEORY"},
        {"slot_index": 2, "question_type": "MCQ", "ability_level": "trung_binh",
         "allowed_bloom_levels": ["Remember", "Understand"], "exam_profile": "THEORY"},
    ]


def _catalog():
    quote = "Tồn tại xã hội quyết định ý thức xã hội."
    return {"C1S1": {"chunk_id": uuid.UUID("00000000-0000-0000-0000-000000000001"),
                     "evidence_quote": quote, "evidence_start": 0, "evidence_end": len(quote)}}


def _raw_tf(**changes):
    return {"slot_index": 1, "bloom_level": "Remember",
            "stem": "Tồn tại xã hội quyết định ý thức xã hội.",
            "truth_value": "TRUE", "explanation": "Mệnh đề thể hiện quan hệ được nguồn nêu rõ.",
            "sources": [{"evidence_id": "C1S1"}], **changes}


def _raw_mcq():
    return {"slot_index": 2, "bloom_level": "Remember",
            "stem": "Yếu tố nào quyết định ý thức xã hội?",
            "options": ["Tồn tại xã hội", "Một tập quán riêng lẻ", "Một quan điểm cá nhân", "Cảm giác nhất thời"],
            "correct_index": 0, "explanation": "Nguồn nêu rõ tồn tại xã hội quyết định ý thức xã hội.",
            "sources": [{"evidence_id": "C1S1"}]}


def _validate(parsed):
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.last_diagnostics = []
    return generator._validate_partial_output(parsed, _slots(), _catalog())


@pytest.mark.parametrize("truth", ["TRUE", "FALSE"])
def test_mixed_compact_response_normalizes_both_types_and_trusts_slot_metadata(truth):
    raw = _raw_tf(truth_value=truth, question_type="ESSAY", ability_level="gioi")
    parsed = normalize_mcq_wire_output({"questions": [raw, _raw_mcq()]}, _slots())
    questions = _validate(parsed)
    assert len(questions) == 2
    true_false, mcq = questions
    assert (true_false.slot_index, true_false.question_type, true_false.ability_level) == (1, "TRUE_FALSE", "trung_binh")
    assert true_false.answer_text == truth
    assert true_false.options == [] and true_false.rubric == []
    assert mcq.answer_text == mcq.options[0].text
    assert len(mcq.options) == 4 and sum(option.is_correct for option in mcq.options) == 1


@pytest.mark.parametrize("truth", [True, False, 1, None, "UNKNOWN"])
def test_malformed_compact_truth_does_not_fall_back_to_shadow_legacy_answer(truth):
    raw = _raw_tf(truth_value=truth, question_type="TRUE_FALSE", ability_level="trung_binh",
                  answer_text="TRUE", options=[], rubric=[])
    parsed = normalize_mcq_wire_output({"questions": [raw, _raw_mcq()]}, _slots())
    questions = _validate(parsed)
    assert [question.slot_index for question in questions] == [2]


@pytest.mark.parametrize("wrong_slot", [True, 2, 999])
def test_compact_truth_cannot_bind_to_bool_unknown_or_mcq_slot(wrong_slot):
    raw = _raw_tf(slot_index=wrong_slot, question_type="TRUE_FALSE", ability_level="trung_binh",
                  answer_text="TRUE", options=[], rubric=[])
    parsed = normalize_mcq_wire_output({"questions": [raw, _raw_mcq()]}, _slots())
    questions = _validate(parsed)
    assert [question.slot_index for question in questions] == [2]


def test_legacy_full_true_false_shape_still_validates():
    raw = _raw_tf(question_type="TRUE_FALSE", ability_level="trung_binh", answer_text="TRUE",
                  options=[], rubric=[])
    del raw["truth_value"]
    parsed = normalize_mcq_wire_output({"questions": [raw]}, _slots())
    questions = _validate(parsed)
    assert len(questions) == 1 and questions[0].question_type == "TRUE_FALSE"


def test_mixed_ninerouter_payload_requests_compact_closed_question_schema():
    payload, _, _ = compact_payload(None, _slots(), _catalog(), [], provider="ninerouter")
    user_content = payload["messages"][1]["content"]
    request, raw_schema = user_content.split("\nJSON schema:", 1)
    assert len(json.loads(request)["slots"]) == 2
    schema = json.loads(raw_schema)
    serialized = json.dumps(schema)
    assert "truth_value" in serialized and "correct_index" in serialized
    assert "answer_text" not in serialized
    assert "is_correct" not in serialized


@pytest.mark.parametrize("index", [True, -1, None, 0])
def test_compact_mcq_index_on_true_false_slot_cannot_fall_back_to_shadow_legacy_answer(index):
    raw = _raw_tf(correct_index=index, question_type="TRUE_FALSE", ability_level="trung_binh",
                  answer_text="TRUE", options=[], rubric=[])
    del raw["truth_value"]
    parsed = normalize_mcq_wire_output({"questions": [raw, _raw_mcq()]}, _slots())
    questions = _validate(parsed)
    assert [question.slot_index for question in questions] == [2]
