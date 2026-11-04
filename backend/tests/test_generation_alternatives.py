"""Bounded alternative candidates for small Kiro repair requests."""
import copy
import json
import uuid

from app.models.chunk import DocumentChunk
from app.services.generation_fallback import compact_payload
from app.services.llm_generator import LLMGenerator


def _fixture():
    content = (
        "Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ. "
        "Sao lưu định kỳ giúp khôi phục dữ liệu quan trọng khi thiết bị lưu trữ bị hỏng."
    )
    chunk = DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0, content=content,
        token_count=40, char_start=0, char_end=len(content), content_sha256="qa-alternatives",
        vector_id=str(uuid.uuid4()), embedding_model="test", embedding_dimension=768,
    )
    generator = LLMGenerator(use_mock=True)
    slots = [{"slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh",
              "allowed_bloom_levels": ["Remember", "Understand"]}
             for index in (1, 2)]
    return generator, chunk, slots, generator._build_evidence_catalog([chunk])


def _candidate(slot=1, alternate=False):
    if slot == 2:
        stem = "Sao lưu định kỳ giúp khôi phục dữ liệu khi xảy ra sự cố nào?"
        correct = "Thiết bị lưu trữ bị hỏng"
        source = "C1S2"
    else:
        stem = ("Khóa chính trong bảng dữ liệu quan hệ được dùng để làm gì?" if alternate else
                "Trong cơ sở dữ liệu quan hệ, khóa chính có vai trò định danh gì?")
        correct = "Định danh duy nhất một hàng trong bảng dữ liệu quan hệ"
        source = "C1S1"
    return {"slot_index": slot, "question_type": "MCQ", "ability_level": "trung_binh",
            "bloom_level": "Remember", "stem": stem,
            "options": [{"text": correct, "is_correct": True},
                        {"text": "Ghi nhật ký hoạt động người dùng", "is_correct": False},
                        {"text": "Mã hóa toàn bộ ổ đĩa", "is_correct": False},
                        {"text": "Tự động cập nhật giao diện", "is_correct": False}],
            "answer_text": correct, "explanation": "Đáp án dựa trên mệnh đề nguồn tương ứng.",
            "rubric": [], "sources": [{"evidence_id": source}]}


def test_small_kiro_repair_requests_two_bounded_candidates_per_slot():
    generator, chunk, slots, catalog = _fixture()
    slots = generator.plan_source_focus(slots, [chunk])
    payload, _, _ = compact_payload(
        generator, slots, catalog, [], provider="ninerouter", alternatives_per_slot=2,
    )
    request_text, schema_text = payload["messages"][-1]["content"].split("\nJSON schema:", 1)
    request = json.loads(request_text)
    schema = json.loads(schema_text)
    assert request["candidates_per_slot"] == 2
    assert schema["properties"]["questions"]["maxItems"] == 2 * len(slots)
    instruction = payload["messages"][0]["content"].casefold()
    assert ("two" in instruction or "2" in instruction) and "candidate" in instruction


def test_alternatives_keep_first_valid_and_ignore_extras_for_filled_slots():
    generator, _chunk, slots, catalog = _fixture()
    first, extra = _candidate(1), _candidate(1, alternate=True)
    output = generator._validate_partial_output(
        {"questions": [first, extra, _candidate(2)]}, slots, catalog, allow_alternatives=True,
    )
    assert [(question.slot_index, question.stem) for question in output] == [
        (1, first["stem"]), (2, _candidate(2)["stem"]),
    ]
    assert not any(item["code"] == "SLOT_MISMATCH" for item in generator.last_diagnostics)


def test_invalid_first_candidate_does_not_block_later_valid_alternative():
    generator, _chunk, slots, catalog = _fixture()
    invalid = copy.deepcopy(_candidate(1))
    invalid["options"] = invalid["options"][:1]
    valid = _candidate(1, alternate=True)
    output = generator._validate_partial_output(
        {"questions": [invalid, valid, _candidate(2)]}, slots, catalog, allow_alternatives=True,
    )
    assert [question.slot_index for question in output] == [1, 2]
    assert output[0].stem == valid["stem"]
    assert any(item["code"] == "INVALID_QUESTION_SCHEMA" for item in generator.last_diagnostics)
    assert not any(item["code"] == "SLOT_MISMATCH" for item in generator.last_diagnostics)


def test_alternative_mode_still_rejects_unknown_slot():
    generator, _chunk, slots, catalog = _fixture()
    output = generator._validate_partial_output(
        {"questions": [_candidate(1), _candidate(99)]}, slots, catalog, allow_alternatives=True,
    )
    assert [question.slot_index for question in output] == [1]
    assert any(item["code"] == "SLOT_MISMATCH" for item in generator.last_diagnostics)


def test_default_mode_preserves_duplicate_slot_rejection():
    generator, _chunk, slots, catalog = _fixture()
    first = _candidate(1)
    output = generator._validate_partial_output(
        {"questions": [first, _candidate(1, alternate=True)]}, slots, catalog,
    )
    assert len(output) == 1 and output[0].stem == first["stem"]
    assert any(item["code"] == "SLOT_MISMATCH" for item in generator.last_diagnostics)
