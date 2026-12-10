"""Regressions from the 2026-11-03 philosophy chapter 2 paper."""
import json
import random
import uuid

from app.models.chunk import DocumentChunk
from app.schemas.question import GeneratedQuestion, allocate_questions_by_matrix
from app.services.generation_fallback import compact_payload
from app.services.job_runner import _mcq_answer_positions, _ordered_mcq_options
from app.services.llm_generator import LLMGenerator, source_can_anchor_question
from app.services.question_quality import (bloom_operation_issue, evidence_coverage_issue,
                                           mcq_option_issue, meta_framing_issue, source_metadata_issue)


def _chunk(content: str, index: int, start: int) -> DocumentChunk:
    return DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=index,
        content=content, token_count=len(content) // 4,
        char_start=start, char_end=start + len(content),
        content_sha256=str(uuid.uuid4()), vector_id=str(uuid.uuid4()),
        embedding_model="test", embedding_dimension=768,
    )


def _source_chunks():
    first = "\n".join(
        f"Quy tắc thứ {index} mô tả quan hệ giữa tác nhân và kết quả trong một tình huống cụ thể."
        for index in range(30)
    )
    second = "\n".join(
        f"Nguyên tắc khác thứ {index} giải thích tác động của điều kiện đến kết quả thực tế."
        for index in range(3)
    )
    return [_chunk(first, 0, 0), _chunk(second, 1, len(first))]


def _slots():
    return allocate_questions_by_matrix(5, {"trung_binh": 0, "kha": 0, "gioi": 100}, ["MCQ"])


def test_source_focus_spreads_over_eligible_chunks():
    chunks = _source_chunks()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog(chunks)
    focused = generator.plan_source_focus(_slots(), chunks)
    focused_chunks = {catalog[slot["preferred_evidence_ids"][0]]["chunk_id"] for slot in focused}
    assert focused_chunks == {chunk.id for chunk in chunks}


def test_topic_outline_and_study_direction_are_not_primary_evidence():
    assert not source_can_anchor_question("CHƯƠNG 2: KHÁI LƯỢC TRIẾT HỌC TRƯỚC MÁC\n\n2.1.")
    assert not source_can_anchor_question("- Những quan niệm về nhà nước độc lập và ngang hàng với quốc gia khác.")
    assert not source_can_anchor_question("Nghiên cứu chương này cho phép sinh viên đánh giá giá trị lịch sử của các học thuyết.")
    assert source_can_anchor_question("Hệ điều hành quản lý tài nguyên và cho phép nhiều tiến trình chia sẻ bộ xử lý.")
    assert not source_can_anchor_question("Tài liệu tổng hợp phục vụ kiểm thử kỹ thuật và hướng dẫn quy trình tạo đề.")
    assert not source_can_anchor_question(
        "Đây là nội dung bài học giả lập, không phải ngân hàng câu hỏi hoặc kết quả đánh giá của giảng viên."
    )


def test_source_document_purpose_is_not_an_exam_question():
    question = _question(
        'Tài liệu "HỌC LIỆU QA TỔNG HỢP" được biên soạn nhằm mục đích nào?',
        "Tài liệu tổng hợp phục vụ kiểm thử kỹ thuật.", bloom="Remember",
    )
    assert source_metadata_issue(question) == "SOURCE_METADATA_QUESTION"


def test_ninerouter_payload_preserves_per_slot_evidence_focus():
    chunks = _source_chunks()
    generator = LLMGenerator(use_mock=True)
    focused = generator.plan_source_focus(_slots(), chunks)
    payload, _, _ = compact_payload(generator, focused[:2], generator._build_evidence_catalog(chunks), [], provider="ninerouter")
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert [slot["preferred_evidence_ids"] for slot in request["slots"]] == [
        slot["preferred_evidence_ids"] for slot in focused[:2]
    ]
    assert [slot["focus_evidence"]["evidence_id"] for slot in request["slots"]] == [
        slot["preferred_evidence_ids"][0] for slot in focused[:2]
    ]


def test_compact_payload_does_not_add_adjacent_study_directions():
    content = (
        "Lịch sử môn học là quá trình phát triển của các hệ thống tư tưởng nối tiếp nhau. "
        "Nghiên cứu chương này cho phép sinh viên đánh giá giá trị của các hệ thống tư tưởng."
    )
    chunk = _chunk(content, 0, 0)
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog([chunk])
    slots = generator.plan_source_focus(_slots()[:1], [chunk])
    payload, _, _ = compact_payload(generator, slots, catalog, [], provider="ninerouter")
    request = json.loads(payload["messages"][1]["content"].split("\nJSON schema:", 1)[0])
    assert len(request["evidence"]) == 1
    assert "Nghiên cứu chương này" not in request["evidence"][0]["quote"]


def test_output_citing_another_slots_source_is_rejected():
    chunks = _source_chunks()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog(chunks)
    slots = generator.plan_source_focus(
        allocate_questions_by_matrix(2, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["MCQ"]), chunks
    )
    wrong_source = catalog[slots[1]["preferred_evidence_ids"][0]]
    raw = generator._generate_mock_questions(slots[:1], [chunks[0]]).questions[0].model_dump(mode="json")
    raw["slot_index"] = 1
    raw["sources"] = [{**wrong_source, "chunk_id": str(wrong_source["chunk_id"])}]
    assert generator._validate_partial_output({"questions": [raw]}, slots[:1], catalog) == []
    assert generator.last_diagnostics[-1]["code"] == "PREFERRED_EVIDENCE_MISSING"


def test_alternate_evidence_in_focused_chunk_can_be_used():
    chunks = _source_chunks()
    generator = LLMGenerator(use_mock=True)
    catalog = generator._build_evidence_catalog(chunks)
    slot = generator.plan_source_focus(
        allocate_questions_by_matrix(1, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["MCQ"]), chunks
    )[0]
    alternate = next(source for key, source in catalog.items()
                     if source["chunk_id"] == chunks[0].id and key != slot["preferred_evidence_ids"][0])
    raw = generator._generate_mock_questions([slot], [chunks[0]]).questions[0].model_dump(mode="json")
    raw["sources"] = [{**alternate, "chunk_id": str(alternate["chunk_id"])}]
    assert len(generator._validate_partial_output({"questions": [raw]}, [slot], catalog)) == 1


def _question(stem: str, quote: str, bloom: str = "Evaluate") -> GeneratedQuestion:
    correct = "Đề xuất A phù hợp vì kiểm soát truy cập, sao lưu định kỳ và kiểm tra toàn vẹn dữ liệu."
    return GeneratedQuestion.model_validate({
        "question_type": "MCQ", "ability_level": (
            "trung_binh" if bloom in {"Remember", "Understand"} else
            "kha" if bloom in {"Apply", "Analyze"} else "gioi"
        ), "bloom_level": bloom,
        "stem": stem,
        "options": [
            {"text": correct, "is_correct": True},
            {"text": "Đề xuất B chỉ sao lưu theo lịch cố định.", "is_correct": False},
            {"text": "Đề xuất C chỉ kiểm tra toàn vẹn dữ liệu.", "is_correct": False},
            {"text": "Đề xuất D chỉ kiểm soát truy cập.", "is_correct": False},
        ],
        "answer_text": correct, "explanation": "Nguồn mô tả ba biện pháp bảo vệ dữ liệu.",
        "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                     "evidence_start": 0, "evidence_end": len(quote)}],
    })


def test_high_bloom_answer_restated_in_stem_is_rejected():
    question = _question(
        "Đề xuất A kiểm soát truy cập, sao lưu định kỳ và kiểm tra toàn vẹn dữ liệu. "
        "Đề xuất B chỉ sao lưu. Theo tiêu chí bảo vệ dữ liệu toàn diện, chọn đề xuất nào?",
        "Kiểm soát truy cập, sao lưu định kỳ và kiểm tra toàn vẹn là ba biện pháp bảo vệ dữ liệu.",
    )
    assert bloom_operation_issue(question) == "HIGH_BLOOM_ANSWER_RESTATES_STEM"


def test_topic_outline_cannot_support_high_bloom_answer():
    question = _question(
        "Một đơn vị chọn giữa hai biện pháp bảo vệ dữ liệu. Theo tiêu chí an toàn, phương án nào phù hợp?",
        "- Những biện pháp bảo vệ dữ liệu và các vấn đề an toàn thông tin quan trọng.",
    )
    assert evidence_coverage_issue(question) == "SOURCE_ONLY_TOPIC_OUTLINE"


def test_outline_and_truncated_line_cannot_support_recall_or_understand_either():
    outline = _question(
        "Vì sao dân số và môi trường quan trọng đối với sự phát triển xã hội?",
        "Vai trò dân số và môi trường đối với sự phát triển xã hội.", bloom="Understand",
    )
    assert evidence_coverage_issue(outline) == "SOURCE_ONLY_TOPIC_OUTLINE"
    truncated = _question(
        "Để nhận thức quy luật xã hội cần phương pháp nào?",
        "- Để nhận thức qui luật xã hội cần có phương pháp khái quát hoá và", bloom="Remember",
    )
    assert evidence_coverage_issue(truncated) == "SOURCE_ONLY_TOPIC_OUTLINE"


def test_named_textbook_topic_is_not_application_even_with_a_decorative_scenario():
    question = _question(
        "Trong một cuộc tranh luận, có người cho rằng con người không thể nhận thức thế giới. "
        "Lập luận này trực tiếp liên quan đến nội dung nào sau đây?",
        "Lý luận nhận thức trả lời câu hỏi con người có khả năng nhận thức thế giới khách quan hay không.",
        bloom="Apply",
    )
    assert bloom_operation_issue(question) == "SOURCE_RECALL_AS_HIGH_BLOOM"


def test_study_direction_cannot_be_added_as_extra_high_bloom_evidence():
    question = _question(
        "Một đơn vị chọn giữa hai biện pháp bảo vệ dữ liệu. Theo tiêu chí an toàn, phương án nào phù hợp?",
        "Kiểm soát truy cập giúp ngăn người lạ đọc dữ liệu quan trọng.",
    )
    direction = "Nghiên cứu chương này cho phép sinh viên đánh giá những biện pháp bảo vệ dữ liệu."
    question.sources.append(question.sources[0].model_copy(update={
        "evidence_quote": direction, "evidence_end": len(direction),
    }))
    assert evidence_coverage_issue(question) == "SOURCE_HAS_TOPIC_OUTLINE"


def test_unrelated_extra_citation_is_rejected():
    question = _question(
        "Một hệ thống quản lý thư viện có bảng SACH và TAC_GIA. Cột ma_tac_gia trong bảng SACH "
        "là khóa ngoại tham chiếu đến TAC_GIA. Khi thêm sách với ma_tac_gia = 105 nhưng mã này "
        "không tồn tại trong TAC_GIA, hệ thống xử lý thế nào?",
        "Khóa ngoại ràng buộc một giá trị phải tham chiếu đến hàng tồn tại ở bảng khác.",
        bloom="Apply",
    )
    question.answer_text = "Từ chối thêm hàng vì vi phạm ràng buộc khóa ngoại"
    question.options[0].text = question.answer_text
    extra = "Dữ liệu quan hệ và giao dịch. Khóa chính định danh duy nhất một hàng."
    question.sources.append(question.sources[0].model_copy(update={
        "evidence_quote": extra, "evidence_end": len(extra),
    }))
    assert evidence_coverage_issue(question) == "UNRELATED_EVIDENCE_QUOTE"


def test_two_options_naming_the_same_proposal_are_ambiguous():
    question = _question(
        "Một hệ thống có hai đề xuất A và B. Theo tiêu chí bảo mật, chọn đề xuất nào?",
        "Phân quyền ngăn người dùng đọc tài nguyên không thuộc quyền sở hữu.",
    )
    question.options[0].text = "Đề xuất B, vì kiểm soát quyền truy cập"
    question.options[3].text = "Đề xuất B, vì xác thực chưa đủ để bảo vệ tài nguyên"
    assert mcq_option_issue(question) == "AMBIGUOUS_OPTION_TARGET"


def test_artificial_textbook_scenario_is_rejected_unless_source_teaches_it():
    stem = "Một nhóm biên soạn giáo trình cần chọn giữa hai phương án. Theo tiêu chí an toàn, phương án nào phù hợp?"
    subject_source = "Kiểm soát truy cập giúp ngăn truy cập trái phép vào dữ liệu quan trọng."
    teaching_source = "Biên soạn giáo trình cần đưa ví dụ về kiểm soát truy cập và sao lưu dữ liệu."
    assert meta_framing_issue(_question(stem, subject_source)) == "OFF_TOPIC_META_SCENARIO"
    assert meta_framing_issue(_question(stem, teaching_source)) is None
    lecture_stem = "Một giảng viên thiết kế bài giảng về kiểm soát truy cập; theo tiêu chí an toàn, chọn cách nào?"
    assert meta_framing_issue(_question(lecture_stem, subject_source)) == "OFF_TOPIC_META_SCENARIO"


def test_rephrased_questions_using_same_evidence_are_duplicates():
    from app.services.question_quality import source_framing_duplicate
    quote = "Kiểm soát truy cập và sao lưu định kỳ đều giúp bảo vệ dữ liệu quan trọng."
    first = _question(
        "Một đơn vị cần bảo vệ dữ liệu quan trọng. Đề xuất A kết hợp kiểm soát truy cập "
        "và sao lưu định kỳ. Theo tiêu chí bảo vệ dữ liệu, nên chọn đề xuất nào?", quote,
    )
    second = _question(
        "Một tổ chức cần bảo vệ dữ liệu quan trọng. Phương án A có kiểm soát truy cập "
        "và sao lưu định kỳ. Theo tiêu chí bảo vệ dữ liệu, phương án nào phù hợp?", quote,
    )
    assert source_framing_duplicate(second, first)


def test_different_bloom_or_different_evidence_is_not_source_framing_duplicate():
    from app.services.question_quality import source_framing_duplicate
    stem = "Một đơn vị cần bảo vệ dữ liệu quan trọng. Theo tiêu chí an toàn, nên chọn phương án nào?"
    first = _question(stem, "Kiểm soát truy cập giúp ngăn người lạ đọc dữ liệu quan trọng.")
    other_source = _question(stem, "Sao lưu định kỳ giúp khôi phục dữ liệu khi có lỗi.")
    other_bloom = _question(stem, first.sources[0].evidence_quote, bloom="Create")
    assert not source_framing_duplicate(first, other_source)
    assert not source_framing_duplicate(first, other_bloom)


def test_mcq_correct_positions_are_balanced_and_keep_answer_text():
    slots = allocate_questions_by_matrix(20, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["MCQ"])
    positions = _mcq_answer_positions(slots, random.Random(7))
    assert sorted(positions.values()) == [0] * 5 + [1] * 5 + [2] * 5 + [3] * 5
    question = _question("Một tình huống cần bảo vệ dữ liệu, chọn phương án nào?",
                         "Kiểm soát truy cập giúp ngăn truy cập trái phép.")
    for target in range(4):
        ordered = _ordered_mcq_options(question, target)
        assert ordered[target].is_correct
        assert ordered[target].text == question.answer_text
        assert len({option.text for option in ordered}) == 4


def test_high_bloom_legal_category_named_in_stem_is_rejected():
    question = _question(
        "Bà H thực hiện hành vi có lỗi, trái quy định quản lý nhà nước, không cấu thành tội phạm "
        "và bị xử phạt vi phạm hành chính. Hành vi của bà H được xác định là gì?",
        "Vi phạm hành chính là hành vi có lỗi, trái quy định quản lý nhà nước và không phải tội phạm.",
        bloom="Apply",
    )
    question.answer_text = "Vi phạm hành chính, vì hành vi có đủ các dấu hiệu đã nêu."
    assert bloom_operation_issue(question) == "HIGH_BLOOM_ANSWER_RESTATES_STEM"
