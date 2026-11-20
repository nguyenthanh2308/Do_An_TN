"""Theory/TRUE_FALSE regressions at the generation validation seam, with no model calls."""
import uuid

import pytest

from app.schemas.question import GeneratedQuestion
from app.services.llm_generator import LLMGenerator
from app.services.question_quality import (
    bloom_operation_issue, evidence_coverage_issue, meta_framing_issue, needs_semantic_review,
)


def _slot():
    return {"slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"], "exam_profile": "THEORY"}


def _theory_question(answer="TRUE"):
    quote = (
        "Tồn tại xã hội quyết định ý thức xã hội, đồng thời ý thức xã hội có tính độc lập tương đối "
        "và tác động trở lại tồn tại xã hội."
    )
    return GeneratedQuestion.model_validate({
        "slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "kha", "bloom_level": "Analyze",
        "stem": (
            "Tại huyện ven biển An Hòa, cư dân trước đây phụ thuộc nghề đánh bắt thủ công. "
            "Sau khi nhà máy chế biến mở cửa và hình thành tuyến giao thương, quan niệm về việc học nghề "
            "của thanh niên chuyển biến. Một bộ phận vẫn giữ tập quán cũ dù điều kiện kinh tế đã thay đổi. "
            "Nhận định: Sinh hoạt vật chất chi phối đời sống tinh thần, nhưng tập quán có thể biến đổi chậm hơn."
        ),
        "options": [], "answer_text": answer,
        "explanation": ("Tồn tại xã hội quyết định ý thức xã hội; tính độc lập tương đối "
                        "giải thích sự lưu giữ tập quán."),
        "rubric": [],
        "sources": [{"chunk_id": uuid.UUID("00000000-0000-0000-0000-000000000001"),
                     "evidence_quote": quote, "evidence_start": 0, "evidence_end": len(quote)}],
    })


def _generator():
    # Only the real local validator is exercised; no provider or config initialization.
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.last_diagnostics = []
    return generator


def _validate(generator, question, **kwargs):
    return generator._validate_partial_output(
        {"questions": [question.model_dump(mode="json")]}, [_slot()], **kwargs,
    )


def test_paraphrased_theory_case_remains_blocked_without_semantic_review():
    question = _theory_question()
    assert bloom_operation_issue(question) is None
    issue = evidence_coverage_issue(question)
    assert issue == "LOW_EVIDENCE_STEM_COVERAGE"
    assert needs_semantic_review(issue)
    generator = _generator()
    assert _validate(generator, question) == []
    assert generator.last_diagnostics[-1]["code"] == issue


@pytest.mark.parametrize("answer", ["TRUE", "FALSE"])
def test_paraphrased_true_false_can_reach_judge_without_accepting_its_answer(answer):
    question = _theory_question(answer)
    candidates = _validate(_generator(), question, defer_lexical=True)
    assert len(candidates) == 1
    assert candidates[0].answer_text == answer
    # A lexical deferral is not proof: both contradictory labels reach the judge.
    assert evidence_coverage_issue(candidates[0]) == "LOW_EVIDENCE_STEM_COVERAGE"


def test_semantic_deferral_keeps_source_outline_hard_rejection():
    question = _theory_question()
    quote = "- Những đặc điểm của ý thức xã hội và các vấn đề cơ bản cần nghiên cứu."
    question.sources[0].evidence_quote = quote
    question.sources[0].evidence_end = len(quote)
    assert evidence_coverage_issue(question) == "SOURCE_ONLY_TOPIC_OUTLINE"
    assert not needs_semantic_review("SOURCE_ONLY_TOPIC_OUTLINE")
    generator = _generator()
    assert _validate(generator, question, defer_lexical=True) == []
    assert generator.last_diagnostics[-1]["code"] == "SOURCE_ONLY_TOPIC_OUTLINE"


def test_semantic_deferral_keeps_bloom_mismatch_hard_rejection():
    question = _theory_question()
    question.bloom_level = "Remember"
    generator = _generator()
    assert _validate(generator, question, defer_lexical=True) == []
    assert generator.last_diagnostics[-1]["code"] == "INVALID_QUESTION_SCHEMA"


@pytest.mark.parametrize("stem,answer", [
    ("Anh A bị xử phạt vi phạm hành chính. Đây là loại vi phạm pháp luật nào?",
     "Vi phạm hành chính."),
    ("Anh A bị kỷ luật khiển trách vì trái nội quy. Đây là loại vi phạm pháp luật nào?",
     "Vi phạm kỷ luật, vì trái nội quy."),
])
def test_classification_stem_revealing_correct_category_cannot_be_apply(stem, answer):
    quote = "Vi phạm hành chính và vi phạm kỷ luật là hai loại vi phạm khác nhau theo quy định."
    question = GeneratedQuestion.model_validate({
        "slot_index": 1, "question_type": "MCQ", "ability_level": "kha", "bloom_level": "Apply",
        "stem": stem, "options": [{"text": text, "is_correct": index == 0}
                            for index, text in enumerate([answer, "Vi phạm hình sự.",
                                                         "Vi phạm dân sự.", "Không có vi phạm."])],
        "answer_text": answer, "explanation": "Phân loại theo quy định.", "rubric": [],
        "sources": [{"chunk_id": uuid.UUID(int=1), "evidence_quote": quote,
                     "evidence_start": 0, "evidence_end": len(quote)}],
    })
    assert bloom_operation_issue(question) == "HIGH_BLOOM_ANSWER_RESTATES_STEM"


def _verdict(**changes):
    return {"candidate_id": 1, "option_verdicts": [], "statement_truth": "TRUE",
            "actual_bloom": "Analyze", "grounded": True, "self_contained": True,
            "citations_relevant": True, "answer_supported": True,
            "duplicate_of_candidate_id": None, "duplicate_of_prior_index": None, **changes}


@pytest.mark.parametrize("answer,accepted_count", [("TRUE", 1), ("FALSE", 0)])
def test_theory_candidate_requires_independently_matching_truth(answer, accepted_count):
    from app.services.semantic_verifier import review_verdicts

    candidates = _validate(_generator(), _theory_question(answer), defer_lexical=True)
    assert len(candidates) == 1
    accepted, diagnostics = review_verdicts({"verdicts": [_verdict()]}, candidates, [_slot()])
    assert len(accepted) == accepted_count
    if not accepted_count:
        assert diagnostics[-1]["code"] == "SEMANTIC_WRONG_ANSWER"


@pytest.mark.parametrize("verdicts,code", [
    ([], "SEMANTIC_REVIEW_INVALID_VERDICT"),
    ([_verdict(statement_truth="UNKNOWN")], "SEMANTIC_UNSUPPORTED_ANSWER"),
    ([_verdict(grounded=False)], "SEMANTIC_UNSUPPORTED_ANSWER"),
    ([_verdict(citations_relevant=False)], "SEMANTIC_UNRELATED_CITATION"),
    ([_verdict(actual_bloom="Remember")], "SEMANTIC_BLOOM_MISMATCH"),
])
def test_theory_candidate_stays_blocked_when_semantic_evidence_is_insufficient(verdicts, code):
    from app.services.semantic_verifier import review_verdicts

    candidates = _validate(_generator(), _theory_question(), defer_lexical=True)
    assert len(candidates) == 1
    accepted, diagnostics = review_verdicts({"verdicts": verdicts}, candidates, [_slot()])
    assert accepted == []
    assert diagnostics[-1]["code"] == code


def _training_question(stem, quote=None):
    quotes = ([quote] if quote else [
        "Phép biện chứng duy vật bao gồm ba quy luật cơ bản.",
        "Mỗi quy luật phản ánh một mặt khác nhau của sự vận động và phát triển.",
        "Nghiên cứu ba quy luật của phép biện chứng duy vật giúp hiểu quá trình vận động của thế giới khách quan.",
    ])
    sources = []
    cursor = 0
    for evidence in quotes:
        sources.append({"chunk_id": uuid.UUID("00000000-0000-0000-0000-000000000002"),
                        "evidence_quote": evidence, "evidence_start": cursor, "evidence_end": cursor + len(evidence)})
        cursor += len(evidence) + 1
    options = ["Nghiên cứu đầy đủ cả ba quy luật", "Chỉ nghiên cứu một quy luật",
               "Chỉ nghiên cứu hai quy luật", "Bỏ qua cả ba quy luật"]
    return GeneratedQuestion.model_validate({
        "slot_index": 1, "question_type": "MCQ", "ability_level": "gioi", "bloom_level": "Evaluate",
        "stem": stem, "options": [{"text": option, "is_correct": index == 0}
                                    for index, option in enumerate(options)],
        "answer_text": options[0], "explanation": "Mỗi quy luật phản ánh một mặt khác nhau.",
        "rubric": [], "sources": sources,
    })


@pytest.mark.parametrize("stem", [
    "Một viện nghiên cứu triết học cần xây dựng chương trình đào tạo về phép biện chứng duy vật cho cán bộ lý luận. "
    "Theo tiêu chí giúp học viên hiểu rõ nhất quá trình vận động và phát triển của thế giới khách quan, phương án nào tối ưu?",
    "Một nhóm nghiên cứu cần lựa chọn phương pháp giảng dạy về phép biện chứng duy vật. "
    "Theo tiêu chí giúp học viên hiểu rõ nhất quá trình vận động và phát triển của thế giới khách quan, phương án nào tối ưu?",
])
def test_unsourced_training_task_stays_rejected_even_when_lexical_review_is_deferred(stem):
    question = _training_question(stem)
    assert bloom_operation_issue(question) is None
    assert meta_framing_issue(question) == "OFF_TOPIC_META_SCENARIO"
    generator = _generator()
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate", "Create"]}
    assert generator._validate_partial_output(
        {"questions": [question.model_dump(mode="json")]}, [slot], defer_lexical=True,
    ) == []
    assert generator.last_diagnostics[-1]["code"] == "OFF_TOPIC_META_SCENARIO"


@pytest.mark.parametrize("phrase", ["chương trình đào tạo", "phương pháp giảng dạy"])
def test_training_task_is_allowed_when_the_source_teaches_that_domain(phrase):
    question = _training_question(
        f"Một nhóm cần lựa chọn {phrase} về phép biện chứng duy vật. "
        "Theo tiêu chí bao quát đủ các mặt vận động, phương án nào phù hợp?",
        quote=f"Một {phrase} phù hợp bao gồm đủ ba quy luật để giúp học viên liên hệ các mặt vận động khác nhau.",
    )
    assert meta_framing_issue(question) is None


def test_teacher_role_alone_is_not_an_unsourced_training_task():
    question = _training_question(
        "Một giảng viên phân tích quá trình vận động của một hệ thống kinh tế. "
        "Theo tiêu chí bao quát đủ các mặt phát triển, phương án nào phù hợp?",
    )
    assert meta_framing_issue(question) is None
