"""Closed-book question checks; run with unittest without database fixtures."""
import unittest
import uuid
from types import SimpleNamespace

from pydantic import ValidationError

from app.api.v1.endpoints.exams import _ensure_closed_book
from app.core.errors import AppException
from app.schemas.question import GeneratedQuestion, closed_book_violation
from app.services.llm_generator import LLMGenerator
from app.services.question_quality import bloom_operation_issue, evidence_answer_issue, evidence_coverage_issue


class ClosedBookTests(unittest.TestCase):
    def test_analyze_rejects_correct_option_repeated_in_stem(self):
        stem = ("Trong xã hội cộng sản nguyên thủy, quyền lực do toàn xã hội tổ chức ra, "
                "chưa mang tính giai cấp, phục vụ lợi ích của cả cộng đồng. Khi xuất hiện "
                "nhà nước thì quyền lực công cộng đặc biệt được thiết lập. Sự khác biệt cơ "
                "bản nào giữa hai hình thái quyền lực này?")
        answer = ("Quyền lực trong xã hội cộng sản nguyên thủy phục vụ toàn cộng đồng và "
                  "chưa mang tính giai cấp, trong khi quyền lực nhà nước là quyền lực công "
                  "cộng đặc biệt phục vụ giai cấp cầm quyền")
        raw = {
            "question_type": "MCQ", "ability_level": "kha", "bloom_level": "Analyze",
            "stem": stem,
            "options": [{"text": answer, "is_correct": True}]
                       + [{"text": f"Phương án khác {i}", "is_correct": False} for i in range(3)],
            "answer_text": answer, "explanation": "So sánh bản chất quyền lực.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": answer,
                         "evidence_start": 0, "evidence_end": len(answer)}],
        }
        self.assertEqual(bloom_operation_issue(GeneratedQuestion.model_validate(raw)),
                         "HIGH_BLOOM_ANSWER_RESTATES_STEM")

    def test_external_material_and_evidence_id_are_rejected(self):
        for stem in (
            "Theo nội dung học liệu, hãy chọn đáp án đúng.",
            "Dựa trên bài giảng, hãy giải thích thuật toán.",
            "Xem đoạn ở trên và nêu kết quả.",
            "Đọc đoạn văn ở trên rồi trả lời.",
            "Dựa theo giáo trình, hãy tính kết quả.",
            "Đọc C1S1 rồi trả lời.",
            "According to the text, which statement is correct?",
            "According to the cited passage, what follows?",
            "Based on the provided excerpt, explain the result.",
            "Theo đoạn trích, phương án nào đúng?",
            "Dựa trên trích đoạn, hãy giải thích kết quả.",
            "Căn cứ vào trích dẫn, điều nào đúng?",
            "Đọc đoạn trích dưới đây rồi trả lời.",
            "Đọc đoạn trích sau: Theo đoạn trích, điều nào đúng?",
            "Đọc đoạn trích sau: Theo đoạn trích, hãy giải thích nguyên nhân.",
        ):
            with self.subTest(stem=stem):
                self.assertTrue(closed_book_violation(stem))

    def test_self_contained_question_and_course_concept_are_allowed(self):
        for stem in (
            "Trong hệ điều hành, bộ nhớ ảo có vai trò gì?",
            "Cho tiến trình A giữ khóa X và chờ Y; tiến trình B giữ Y và chờ X. Hiện tượng nào xảy ra?",
            "Đọc đoạn sau: CPU điều phối tiến trình. Đoạn này mô tả chức năng nào?",
            "Đọc đoạn trích dưới đây: “CPU điều phối tiến trình.” Theo đoạn trích, bộ phận nào điều phối tiến trình?",
            "Read the following passage: “The scheduler assigns CPU time.” According to the passage, what does the scheduler assign?",
        ):
            with self.subTest(stem=stem):
                self.assertFalse(closed_book_violation(stem))

    def test_generated_question_rejects_reference_in_option(self):
        chunk_id = uuid.uuid4()
        raw = {
            "question_type": "MCQ", "ability_level": "trung_binh", "bloom_level": "Remember",
            "stem": "Phát biểu nào đúng?",
            "options": [
                {"text": "Theo tài liệu, đáp án A đúng.", "is_correct": True},
                {"text": "Đáp án B.", "is_correct": False},
                {"text": "Đáp án C.", "is_correct": False},
                {"text": "Đáp án D.", "is_correct": False},
            ],
            "answer_text": "Theo tài liệu, đáp án A đúng.",
            "explanation": "Nguồn nội bộ.", "rubric": [],
            "sources": [{"chunk_id": chunk_id, "evidence_quote": "Nguồn", "evidence_start": 0, "evidence_end": 5}],
        }
        with self.assertRaises(ValidationError):
            GeneratedQuestion.model_validate(raw)

    def test_review_and_export_guard_catches_legacy_exam(self):
        exam = SimpleNamespace(questions=[SimpleNamespace(
            question_type="MCQ", stem="Theo học liệu, khái niệm nào đúng?", order_index=2,
            answers=[SimpleNamespace(answer_text="Phương án A")],
        )])
        with self.assertRaises(AppException) as caught:
            _ensure_closed_book(exam)
        self.assertEqual(caught.exception.code, "QUESTION_REQUIRES_MATERIAL")
        self.assertEqual(caught.exception.details["question_index"], 2)

    def test_mock_questions_do_not_refer_to_hidden_material(self):
        chunk = SimpleNamespace(id=uuid.uuid4(), content=(
            "Kiểm thử đơn vị xác minh một thành phần. "
            "Kiểm thử tích hợp xác minh tương tác."
        ))
        slots = [
            {"slot_index": i, "question_type": question_type, "ability_level": "trung_binh",
             "allowed_bloom_levels": ["Remember", "Understand"]}
            for i, question_type in enumerate(("MCQ", "TRUE_FALSE", "FILL_BLANK", "ESSAY"), 1)
        ]
        questions = LLMGenerator(api_key="test-only", use_mock=True)._generate_mock_questions(slots, [chunk]).questions
        self.assertEqual(len(questions), 4)
        for question in questions:
            with self.subTest(question_type=question.question_type):
                self.assertFalse(closed_book_violation(question.stem, [option.text for option in question.options]))

    def test_partial_generation_discards_bad_stem_and_keeps_good_question(self):
        chunk = SimpleNamespace(id=uuid.uuid4(), content="Kiểm thử đơn vị xác minh một thành phần.")
        slots = [
            {"slot_index": i, "question_type": "MCQ", "ability_level": "trung_binh",
             "allowed_bloom_levels": ["Remember"]}
            for i in (1, 2)
        ]
        generator = LLMGenerator(api_key="test-only", use_mock=True)
        raw = generator._generate_mock_questions(slots, [chunk]).model_dump(mode="json")["questions"]
        raw[0]["stem"] = "Theo tài liệu, phương án nào đúng?"
        kept = generator._validate_partial_output({"questions": raw}, slots)
        self.assertEqual([item.slot_index for item in kept], [2])

    def test_near_verbatim_question_is_downgraded_to_remember(self):
        source = "Khi tiến trình cha bị hủy, các tiến trình con hoạt động độc lập trong một số hệ thống."
        raw = {
            "slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "trung_binh",
            "bloom_level": "Understand", "stem": source, "options": [],
            "answer_text": "TRUE", "explanation": "Phát biểu đúng.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": source,
                         "evidence_start": 0, "evidence_end": len(source)}],
        }
        generator = LLMGenerator(api_key="test-only")
        slots = [{"slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "trung_binh",
                  "allowed_bloom_levels": ["Remember", "Understand"]}]
        valid = generator._validate_partial_output({"questions": [raw]}, slots)
        self.assertEqual(valid[0].bloom_level, "Remember")
        self.assertEqual(generator.last_diagnostics[-1]["code"], "BLOOM_DOWNGRADED_TO_REMEMBER")

    def test_high_bloom_recall_is_rejected_for_repair(self):
        raw = {
            "slot_index": 1, "question_type": "FILL_BLANK", "ability_level": "gioi",
            "bloom_level": "Evaluate", "stem": "Nếu Allocation khác 0 thì Finish[i] = ___.",
            "options": [], "answer_text": "false", "explanation": "Thuật toán đặt false.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": "if Allocation != 0 then Finish[i] = false",
                         "evidence_start": 0, "evidence_end": 41}],
        }
        generator = LLMGenerator(api_key="test-only")
        slots = [{"slot_index": 1, "question_type": "FILL_BLANK", "ability_level": "gioi",
                  "allowed_bloom_levels": ["Evaluate", "Create"]}]
        self.assertEqual(generator._validate_partial_output({"questions": [raw]}, slots), [])
        self.assertIn(generator.last_diagnostics[-1]["code"],
                      ("SOURCE_RECALL_AS_HIGH_BLOOM", "EVALUATE_MISSING_DECISION_CRITERIA"))

    def test_evaluate_requires_decision_basis(self):
        source = {"chunk_id": uuid.uuid4(), "evidence_quote": "A có độ trễ 5 ms; B có độ trễ 10 ms.",
                  "evidence_start": 0, "evidence_end": 39}
        base = {
            "question_type": "ESSAY", "ability_level": "gioi", "bloom_level": "Evaluate",
            "stem": "Hãy đánh giá xem hệ thống có phù hợp hay không.", "options": [],
            "answer_text": "Không đủ dữ liệu.", "explanation": "Cần có tiêu chí.",
            "rubric": [{"description": "Giải thích", "points": 1}], "sources": [source],
        }
        self.assertEqual(bloom_operation_issue(GeneratedQuestion.model_validate(base)),
                         "EVALUATE_MISSING_DECISION_CRITERIA")
        base["stem"] = "Hãy đánh giá lựa chọn giữa A (5 ms) và B (10 ms) theo tiêu chí độ trễ thấp nhất."
        self.assertIsNone(bloom_operation_issue(GeneratedQuestion.model_validate(base)))

    def test_high_bloom_true_false_combined_source_recall_is_rejected(self):
        first = "Nhân không độc quyền cho phép tiến trình nhường CPU trong chế độ nhân."
        second = "Nhân không độc quyền phải tránh điều kiện tương tranh trên dữ liệu nhân chia sẻ."
        raw = {
            "question_type": "TRUE_FALSE", "ability_level": "kha", "bloom_level": "Analyze",
            "stem": "Nhân không độc quyền cho phép tiến trình nhường CPU trong chế độ nhân và phải tránh điều kiện tương tranh trên dữ liệu nhân chia sẻ.",
            "options": [], "answer_text": "TRUE", "explanation": "Hai mệnh đề được nguồn nêu.", "rubric": [],
            "sources": [
                {"chunk_id": uuid.uuid4(), "evidence_quote": quote, "evidence_start": 0, "evidence_end": len(quote)}
                for quote in (first, second)
            ],
        }
        question = GeneratedQuestion.model_validate(raw)
        self.assertEqual(bloom_operation_issue(question), "SOURCE_RECALL_AS_HIGH_BLOOM")

    def test_fill_blank_answer_requires_cited_evidence(self):
        raw = {
            "slot_index": 1, "question_type": "FILL_BLANK", "ability_level": "trung_binh",
            "bloom_level": "Remember", "stem": "Kỹ thuật thăm dò tốn chi phí; ___ thay thế kỹ thuật này.",
            "options": [], "answer_text": "Ngắt", "explanation": "Kiến thức về ngắt.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": "Kỹ thuật thăm dò tốn chi phí.",
                         "evidence_start": 0, "evidence_end": 28}],
        }
        question = GeneratedQuestion.model_validate(raw)
        self.assertEqual(evidence_answer_issue(question), "FILL_BLANK_ANSWER_NOT_IN_EVIDENCE")
        generator = LLMGenerator(api_key="test-only")
        slots = [{"slot_index": 1, "question_type": "FILL_BLANK", "ability_level": "trung_binh",
                  "allowed_bloom_levels": ["Remember", "Understand"]}]
        self.assertEqual(generator._validate_partial_output({"questions": [raw]}, slots), [])
        self.assertEqual(generator.last_diagnostics[-1]["code"], "FILL_BLANK_ANSWER_NOT_IN_EVIDENCE")

    def test_undefined_one_letter_blank_is_rejected(self):
        quote = "Đặt Work và Finish là vector có độ dài m và n tương ứng."
        raw = {
            "question_type": "FILL_BLANK", "ability_level": "trung_binh", "bloom_level": "Remember",
            "stem": "Đặt Work và Finish là vector có độ dài ___ và n tương ứng.",
            "options": [], "answer_text": "m", "explanation": "Ký hiệu m.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                         "evidence_start": 0, "evidence_end": len(quote)}],
        }
        self.assertEqual(evidence_answer_issue(GeneratedQuestion.model_validate(raw)),
                         "FILL_BLANK_AMBIGUOUS_SYMBOL")

    def test_apply_true_false_restating_two_quotes_is_rejected(self):
        quotes = (
            "Nhân không độc quyền phải được thiết kế cẩn thận để tránh điều kiện tương tranh trên dữ liệu nhân chia sẻ.",
            "Trong kiến trúc SMP, hai tiến trình chế độ nhân có thể chạy đồng thời trên các lõi CPU khác nhau.",
        )
        raw = {
            "question_type": "TRUE_FALSE", "ability_level": "kha", "bloom_level": "Apply",
            "stem": "Trong kiến trúc SMP, hai tiến trình chế độ nhân có thể chạy đồng thời trên các lõi CPU khác nhau, nên nhân không độc quyền phải được thiết kế cẩn thận để tránh điều kiện tương tranh trên dữ liệu nhân chia sẻ.",
            "options": [], "answer_text": "TRUE", "explanation": "Phát biểu đúng.", "rubric": [],
            "sources": [
                {"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                 "evidence_start": 0, "evidence_end": len(quote)} for quote in quotes
            ],
        }
        self.assertEqual(bloom_operation_issue(GeneratedQuestion.model_validate(raw)),
                         "SOURCE_RECALL_AS_HIGH_BLOOM")

    def test_unrelated_evidence_is_rejected_without_calling_a_model(self):
        quote = "Hai cách tiếp cận chung được sử dụng để xử lý miền găng trong hệ điều hành."
        correct = "Tắt ngắt tốn nhiều thời gian khi phải thông báo cho tất cả bộ xử lý."
        raw = {
            "slot_index": 1, "question_type": "MCQ", "ability_level": "kha", "bloom_level": "Analyze",
            "stem": "Trong môi trường đa bộ xử lý, điều gì xảy ra khi tắt ngắt để giải quyết miền găng?",
            "options": [
                {"text": correct, "is_correct": True},
                {"text": "Hệ thống luôn tăng hiệu năng.", "is_correct": False},
                {"text": "Mọi lõi tự động dừng.", "is_correct": False},
                {"text": "Bộ nhớ được mở rộng.", "is_correct": False},
            ],
            "answer_text": correct, "explanation": "Giải thích tắt ngắt.", "rubric": [],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                         "evidence_start": 0, "evidence_end": len(quote)}],
        }
        self.assertEqual(evidence_coverage_issue(GeneratedQuestion.model_validate(raw)),
                         "LOW_EVIDENCE_ANSWER_COVERAGE")
        generator = LLMGenerator(api_key="test-only")
        slots = [{"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
                  "allowed_bloom_levels": ["Apply", "Analyze"]}]
        self.assertEqual(generator._validate_partial_output({"questions": [raw]}, slots), [])
        self.assertEqual(generator.last_diagnostics[-1]["code"], "LOW_EVIDENCE_ANSWER_COVERAGE")

    def test_supported_explanation_passes_coverage_gate(self):
        quote = "Lão hóa tăng dần mức độ ưu tiên của tiến trình khi tiến trình chờ dịch vụ để tránh trì hoãn vô thời hạn."
        raw = {
            "question_type": "ESSAY", "ability_level": "trung_binh", "bloom_level": "Understand",
            "stem": "Giải thích cách lão hóa giúp tránh trì hoãn vô thời hạn khi một tiến trình đang chờ dịch vụ.",
            "options": [], "answer_text": "Lão hóa tăng dần mức độ ưu tiên của tiến trình khi chờ dịch vụ.",
            "explanation": "Nguồn giải thích cơ chế lão hóa.",
            "rubric": [{"description": "Giải thích đúng", "points": 1}],
            "sources": [{"chunk_id": uuid.uuid4(), "evidence_quote": quote,
                         "evidence_start": 0, "evidence_end": len(quote)}],
        }
        self.assertIsNone(evidence_coverage_issue(GeneratedQuestion.model_validate(raw)))


if __name__ == "__main__":
    unittest.main()
