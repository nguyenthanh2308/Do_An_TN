"""Regressions for the slow, partial 20-question UI run on 2026-11-04."""
import json
import re
import uuid

from app.models.chunk import DocumentChunk
from app.schemas.question import GeneratedQuestion
from app.services.generation_fallback import compact_payload
from app.services.llm_generator import LLMGenerator
from app.services.question_quality import _content_words, evidence_coverage_issue, source_can_anchor_question


def test_requirement_definitions_are_knowledge_not_study_instructions():
    assert source_can_anchor_question("Yêu cầu chức năng mô tả hành vi mà hệ thống phải cung cấp cho người dùng.")
    assert not source_can_anchor_question("Yêu cầu sinh viên trình bày các nội dung chính của bài học và giải thích ví dụ.")


def _chunk(content: str) -> DocumentChunk:
    return DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0,
        content=content, token_count=max(1, len(content) // 4),
        char_start=0, char_end=len(content), content_sha256="qa-optimization",
        vector_id=str(uuid.uuid4()), embedding_model="test", embedding_dimension=768,
    )


def _gioi_slot():
    return {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate", "Create"]}


def _rule_chunk():
    return _chunk(
        "Khóa chính định danh duy nhất một hàng trong một bảng dữ liệu. "
        "Nếu một thay đổi trong giao dịch thất bại, rollback phải ngăn dữ liệu bị lưu một phần. "
        "Không giữ giao dịch mở khi chờ dịch vụ qua mạng vì điều đó kéo dài thời gian giữ tài nguyên."
    )


def test_high_bloom_focus_uses_rule_and_keeps_same_paragraph_support():
    chunk = _rule_chunk()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([chunk])
    slot = generator.plan_source_focus([_gioi_slot()], [chunk])[0]
    principal = catalog[slot["preferred_evidence_ids"][0]]["evidence_quote"]
    assert "Nếu" in principal or "vì" in principal
    packet_ids = slot.get("supporting_evidence_ids", [])
    assert len(packet_ids) >= 2
    assert all(catalog[key]["chunk_id"] == chunk.id for key in packet_ids)
    assert any("rollback" in catalog[key]["evidence_quote"] for key in packet_ids)


def test_rule_packet_does_not_cross_paragraph_boundaries_in_same_chunk():
    intro = "Khóa chính định danh duy nhất một hàng trong một bảng dữ liệu quan hệ."
    rule_paragraph = (
        "Nếu một thay đổi trong giao dịch thất bại, rollback phải ngăn dữ liệu bị lưu một phần. "
        "Khi lưu câu hỏi cùng đáp án, giao dịch phải xác nhận toàn bộ thay đổi liên quan trong một lần."
    )
    footer = "Bản sao lưu định kỳ là dữ liệu dự phòng của hệ thống quản lý tài liệu."
    chunk = _chunk(intro + "\n\n" + rule_paragraph + "\n\n" + footer)
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([chunk])
    slot = generator.plan_source_focus([_gioi_slot()], [chunk])[0]
    packet = [catalog[key] for key in slot["supporting_evidence_ids"]]
    left, right = len(intro) + 2, len(intro) + 2 + len(rule_paragraph)
    assert len(packet) >= 2
    assert all(left <= source["evidence_start"] < source["evidence_end"] <= right
               for source in packet)


def test_ninerouter_prompt_keeps_source_text_once_and_supports_four_plans():
    chunk = _rule_chunk()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([chunk])
    slots = generator.plan_source_focus([_gioi_slot()], [chunk])
    payload, _, _ = compact_payload(generator, slots, catalog, [], provider="ninerouter")
    contents = "\n".join(message["content"] for message in payload["messages"])
    quote = catalog[slots[0]["preferred_evidence_ids"][0]]["evidence_quote"]
    assert contents.count(quote) == 1
    system = payload["messages"][0]["content"].casefold()
    assert "name two competing proposals" not in system
    assert re.search(r"criteri(?:on|a)", system) and "options" in system


def test_schema_failure_diagnostic_preserves_slot_without_raw_input():
    chunk = _rule_chunk()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([chunk])
    slots = generator.plan_source_focus([_gioi_slot()], [chunk])
    raw = {
        "slot_index": 1, "question_type": "MCQ", "ability_level": "gioi", "bloom_level": "Evaluate",
        "stem": "Theo tiêu chí toàn vẹn dữ liệu, chọn kế hoạch nào?",
        "options": [{"text": "Rollback toàn bộ", "is_correct": True}],
        "answer_text": "Rollback toàn bộ", "explanation": "Nguồn mô tả rollback.",
        "rubric": [], "sources": [{"evidence_id": slots[0]["preferred_evidence_ids"][0]}],
    }
    assert generator._validate_partial_output({"questions": [raw]}, slots, catalog) == []
    diagnostic = generator.last_diagnostics[-1]
    assert diagnostic["code"] == "INVALID_QUESTION_SCHEMA"
    assert diagnostic["slot_index"] == 1
    assert diagnostic["fields"]
    assert 1 <= len(diagnostic["issues"]) <= 3
    assert all(set(issue) == {"field", "type", "message"} for issue in diagnostic["issues"])
    serialized = json.dumps(diagnostic, ensure_ascii=False)
    assert "input" not in diagnostic and "raw_question" not in diagnostic
    assert raw["stem"] not in serialized
    assert "Rollback toàn bộ" not in serialized


def _apply_question(stem: str, answer: str) -> GeneratedQuestion:
    quote = (
        "Khóa ngoại tham chiếu đến hàng đã tồn tại; thao tác ghi sai liên kết phải bị từ chối."
    )
    return GeneratedQuestion.model_validate({
        "slot_index": 1, "question_type": "MCQ", "ability_level": "kha", "bloom_level": "Apply",
        "stem": stem,
        "options": [{"text": answer, "is_correct": True},
                    {"text": "Tự động thêm tác giả còn thiếu", "is_correct": False},
                    {"text": "Bỏ trường tham chiếu và ghi thành công", "is_correct": False},
                    {"text": "Chấp nhận mọi mã tham chiếu mới", "is_correct": False}],
        "answer_text": answer, "explanation": "Giá trị không trỏ tới hàng tồn tại vi phạm khóa ngoại.",
        "rubric": [], "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                                    "evidence_start": 0, "evidence_end": len(quote)}],
    })


def test_novel_apply_case_with_grounded_answer_is_not_rejected_for_new_case_words():
    question = _apply_question(
        "Một thủ thư vận hành phần mềm quản lý bộ sưu tập số cho khoa nghệ thuật. "
        "Cô nhập cuốn sách có mã S105, nhan đề Hội họa mùa thu, năm xuất bản 2024, "
        "nhà phát hành Ánh Dương và giá bán 180000 đồng. Trường AuthorRef được khai báo "
        "là khóa ngoại tham chiếu Authors. Danh mục Authors hiện chỉ chứa các mã 11, 12, 13, "
        "nhưng cô điền AuthorRef=99 rồi nhấn Lưu. Phần mềm cần xử lý lượt nhập này thế nào?",
        "Từ chối ghi do vi phạm khóa ngoại",
    )
    evidence = _content_words(question.sources[0].evidence_quote)
    stem = _content_words(question.stem)
    answer = _content_words(question.answer_text)
    assert len(stem & evidence) >= 3
    assert len(stem & evidence) / len(stem) < 0.25
    assert len(answer & evidence) / len(answer) >= 0.60
    assert evidence_coverage_issue(question) is None


def test_unrelated_apply_case_still_fails_source_coverage():
    question = _apply_question(
        "Một bệnh nhân sốt cao cần lựa chọn liều thuốc dựa vào xét nghiệm và cân nặng. "
        "Phác đồ điều trị nào thích hợp?",
        "Tăng liều thuốc theo kết quả xét nghiệm",
    )
    assert evidence_coverage_issue(question) in {"LOW_EVIDENCE_STEM_COVERAGE", "LOW_EVIDENCE_ANSWER_COVERAGE"}
