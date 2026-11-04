"""Compact Kiro MCQ wire contract and reasoning-source allocation regressions."""
import json
import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.services import generation_fallback
from app.services.llm_generator import LLMGenerator


def _chunk(content: str, *, index=0, document_id=None, start=0):
    return DocumentChunk(
        id=uuid.uuid4(), document_id=document_id or uuid.uuid4(), chunk_index=index,
        content=content, token_count=max(1, len(content) // 4),
        char_start=start, char_end=start + len(content), content_sha256="qa-wire",
        vector_id=str(uuid.uuid4()), embedding_model="test", embedding_dimension=768,
    )


def _slots(count=1):
    return [{"slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh",
             "allowed_bloom_levels": ["Remember", "Understand"]}
            for index in range(1, count + 1)]


def _source_chunk():
    return _chunk("Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ.")


def _wire(slot_index=1):
    return {
        "slot_index": slot_index, "bloom_level": "Remember",
        "stem": "Khóa chính trong cơ sở dữ liệu quan hệ có vai trò gì?",
        "options": ["Sao lưu toàn bộ cơ sở dữ liệu", "Mã hóa mọi hàng dữ liệu",
                    "Định danh duy nhất một hàng trong bảng dữ liệu quan hệ",
                    "Ghi nhật ký hoạt động người dùng"],
        "correct_index": 2, "explanation": "Nguồn định nghĩa vai trò định danh duy nhất của khóa chính.",
        "sources": [{"evidence_id": "C1S1"}],
    }


def _normalize(parsed, slots):
    return generation_fallback.normalize_mcq_wire_output(parsed, slots)


def test_compact_mcq_expands_trusted_type_ability_and_correct_option():
    wire = _wire()
    # Extra untrusted fields cannot override the requested slot's ability/type.
    wire.update(question_type="ESSAY", ability_level="gioi")
    output = _normalize({"questions": [wire]}, _slots())
    question = output["questions"][0]
    assert question["question_type"] == "MCQ"
    assert question["ability_level"] == "trung_binh"
    assert question["rubric"] == []
    assert question["answer_text"] == wire["options"][2]
    assert [option["is_correct"] for option in question["options"]] == [False, False, True, False]
    assert [option["text"] for option in question["options"]] == wire["options"]
    generator = LLMGenerator(use_mock=True)
    chunk = _source_chunk()
    assert len(generator._validate_partial_output(output, _slots(), generator._build_evidence_catalog([chunk]))) == 1


def test_legacy_full_mcq_output_passes_through_unchanged():
    wire = _wire()
    full = {key: value for key, value in wire.items() if key not in {"correct_index", "options"}}
    full.update(question_type="MCQ", ability_level="trung_binh", rubric=[],
                answer_text=wire["options"][2],
                options=[{"text": text, "is_correct": index == 2}
                         for index, text in enumerate(wire["options"])])
    parsed = {"questions": [full]}
    assert _normalize(parsed, _slots()) == parsed


@pytest.mark.parametrize("invalid_index", [-1, 4, True, False, 1.0, "2"])
def test_invalid_wire_correct_index_rejects_only_that_item(invalid_index):
    valid, invalid = _wire(1), _wire(2)
    invalid["correct_index"] = invalid_index
    output = _normalize({"questions": [valid, invalid]}, _slots(2))
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([_source_chunk()])
    accepted = generator._validate_partial_output(output, _slots(2), catalog)
    assert [question.slot_index for question in accepted] == [1]
    assert any(item["code"] == "INVALID_QUESTION_SCHEMA" and item.get("slot_index") == 2
               for item in generator.last_diagnostics)


@pytest.mark.parametrize("bad_option", [{"text": "Không phải chuỗi"}, 123, None, True])
def test_nonstring_wire_option_rejects_only_that_item(bad_option):
    valid, invalid = _wire(1), _wire(2)
    invalid["options"][0] = bad_option
    output = _normalize({"questions": [valid, invalid]}, _slots(2))
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([_source_chunk()])
    accepted = generator._validate_partial_output(output, _slots(2), catalog)
    assert [question.slot_index for question in accepted] == [1]


def test_unknown_wire_slot_cannot_be_rebound_to_a_requested_slot():
    output = _normalize({"questions": [_wire(1), _wire(99)]}, _slots(2))
    generator = LLMGenerator(use_mock=True)
    accepted = generator._validate_partial_output(
        output, _slots(2), generator._build_evidence_catalog([_source_chunk()]),
    )
    assert [question.slot_index for question in accepted] == [1]


def test_kiro_mcq_schema_requests_compact_options_and_index_only():
    generator = LLMGenerator(use_mock=True)
    chunk = _source_chunk()
    slots = generator.plan_source_focus(_slots(), [chunk])
    payload, _, _ = generation_fallback.compact_payload(
        generator, slots, generator._build_evidence_catalog([chunk]), [], provider="ninerouter",
    )
    schema = json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[1])
    properties = schema["properties"]["questions"]["items"]["properties"]
    assert properties["options"]["items"]["type"].casefold() == "string"
    assert properties["correct_index"]["type"].casefold() == "integer"
    assert properties["correct_index"]["minimum"] == 0
    assert properties["correct_index"]["maximum"] == 3
    assert not {"answer_text", "question_type", "ability_level", "rubric"} & set(properties)


def test_high_bloom_searches_rich_rule_chunk_instead_of_fixed_definition_chunk():
    document_id = uuid.uuid4()
    definition = _chunk(
        "Khóa chính định danh duy nhất một hàng trong một bảng dữ liệu quan hệ.",
        document_id=document_id,
    )
    rules = _chunk(
        "Nếu một thay đổi trong giao dịch thất bại, rollback phải ngăn dữ liệu bị lưu một phần. "
        "Không giữ giao dịch mở khi chờ dịch vụ qua mạng vì điều đó kéo dài thời gian giữ tài nguyên.",
        index=1, document_id=document_id, start=len(definition.content) + 2,
    )
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([definition, rules])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate", "Create"]}
    focused = generator.plan_source_focus([slot], [definition, rules])[0]
    assert catalog[focused["preferred_evidence_ids"][0]]["chunk_id"] == rules.id
    assert len(focused["supporting_evidence_ids"]) >= 2
