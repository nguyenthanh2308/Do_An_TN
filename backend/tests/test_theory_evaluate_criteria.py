"""Theory argument critique reaches semantic review without weakening Evaluate structure."""
import uuid

import pytest

from app.schemas.question import GeneratedQuestion
from app.services.llm_generator import LLMGenerator
from app.services.question_quality import bloom_operation_issue


SOURCE = ("Quan điểm toàn diện đòi hỏi xem xét các mặt và mối liên hệ bên trong, bên ngoài của sự vật, "
          "không được tuyệt đối hóa một yếu tố riêng lẻ.")


def _question(stem):
    options = ["A bỏ qua mối liên hệ bên ngoài", "A đúng vì máy móc quyết định mọi kết quả",
               "B sai vì không có quan hệ ngoài doanh nghiệp", "Không thể xét quan hệ giữa các yếu tố"]
    return GeneratedQuestion.model_validate({
        "slot_index": 1, "question_type": "MCQ", "ability_level": "gioi", "bloom_level": "Evaluate",
        "stem": stem, "options": [{"text": text, "is_correct": index == 0} for index, text in enumerate(options)],
        "answer_text": options[0], "explanation": "Nguồn yêu cầu xét cả mối liên hệ bên trong và bên ngoài.",
        "rubric": [], "sources": [{"chunk_id": uuid.UUID("00000000-0000-0000-0000-000000000003"),
                                    "evidence_quote": SOURCE, "evidence_start": 0, "evidence_end": len(SOURCE)}],
    })


def _slot():
    return {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate", "Create"], "exam_profile": "THEORY"}


def _validate(question):
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.last_diagnostics = []
    candidates = generator._validate_partial_output(
        {"questions": [question.model_dump(mode="json")]}, [_slot()], defer_lexical=True,
    )
    return candidates, generator.last_diagnostics


def _critique_stem(action="phản biện", basis="nguyên tắc xem xét toàn diện"):
    return ("Một nhóm nghiên cứu việc giảm năng suất. "
            "Lập luận A: chỉ thay máy móc là đủ vì mọi nguyên nhân đều nằm bên trong doanh nghiệp. "
            "Lập luận B: cũng cần xem xét quan hệ với nhà cung cấp và thị trường. "
            f"Theo {basis}, hãy {action} lập luận A.")


@pytest.mark.parametrize("action,basis", [
    ("phản biện", "nguyên tắc xem xét toàn diện"),
    ("phản bác", "chuẩn mực xem xét đầy đủ các mối liên hệ"),
    ("phê phán", "tiêu chuẩn xem xét tất cả các mặt"),
    ("phản bác", "tiêu chí xem xét đầy đủ các mối liên hệ"),
    ("phản biện", "tính nhất quán với yêu cầu xem xét cả mối liên hệ bên trong và bên ngoài"),
    ("phê phán", "tính thuyết phục khi giải thích các mối liên hệ bên trong và bên ngoài"),
])
def test_explicit_criterion_argument_critique_reaches_real_validation_seam(action, basis):
    question = _question(_critique_stem(action, basis))
    candidates, diagnostics = _validate(question)
    assert len(candidates) == 1, diagnostics
    assert candidates[0].bloom_level == "Evaluate"


@pytest.mark.parametrize("stem", [
    "Lập luận A: chỉ thay máy móc là đủ. Hãy phản biện lập luận A.",
    "Lập luận A: chỉ thay máy móc là đủ. Hãy phản bác lập luận A.",
    "Lập luận A: chỉ thay máy móc là đủ. Hãy phê phán lập luận A.",
    "Lập luận A: chỉ thay máy móc là đủ. Hãy phản biện lập luận A so với lập luận B: phải xem xét quan hệ bên ngoài.",
])
def test_critique_without_explicit_criteria_remains_rejected(stem):
    question = _question(stem)
    candidates, diagnostics = _validate(question)
    assert candidates == []
    assert diagnostics[-1]["code"] == "EVALUATE_MISSING_DECISION_CRITERIA"


@pytest.mark.parametrize("stem", [
    "Theo nguyên tắc toàn diện, hãy phản biện một lập luận.",
    "Theo tính nhất quán, hãy phản bác một quan điểm về mâu thuẫn.",
    "Theo tiêu chuẩn khách quan, phê phán khái niệm mâu thuẫn là gì?",
    "Theo chuẩn mực toàn diện, lập luận A: mọi nguyên nhân đều nằm bên trong doanh nghiệp.",
])
def test_decorative_evaluate_with_no_printed_argument_or_no_judgment_stays_rejected(stem):
    question = _question(stem)
    candidates, diagnostics = _validate(question)
    assert candidates == []
    assert diagnostics[-1]["code"] == "EVALUATE_MISSING_DECISION_CRITERIA"


def test_near_verbatim_source_recall_still_fails_before_evaluate_criteria_checks():
    question = _question(SOURCE)
    assert bloom_operation_issue(question) == "SOURCE_RECALL_AS_HIGH_BLOOM"
    candidates, diagnostics = _validate(question)
    assert candidates == []
    assert diagnostics[-1]["code"] == "SOURCE_RECALL_AS_HIGH_BLOOM"


def _verdict(**changes):
    return {"candidate_id": 1, "option_verdicts": ["CORRECT", "INCORRECT", "INCORRECT", "INCORRECT"],
            "statement_truth": "NOT_APPLICABLE", "actual_bloom": "Evaluate",
            "grounded": True, "self_contained": True, "citations_relevant": True, "answer_supported": True,
            "duplicate_of_candidate_id": None, "duplicate_of_prior_index": None, **changes}


@pytest.mark.parametrize("verdicts,expected_count", [
    ([], 0),
    ([_verdict(actual_bloom="Remember")], 0),
    ([_verdict(grounded=False)], 0),
    ([_verdict()], 1),
])
def test_lexically_valid_critique_still_requires_independent_semantic_approval(verdicts, expected_count):
    from app.services.semantic_verifier import review_verdicts

    candidates, diagnostics = _validate(_question(_critique_stem()))
    assert len(candidates) == 1, diagnostics
    accepted, _ = review_verdicts({"verdicts": verdicts}, candidates, [_slot()])
    assert len(accepted) == expected_count


def test_theory_gioi_source_plan_requires_competing_arguments():
    from test_generation_semantic_gate import chunk
    planned=LLMGenerator().plan_source_focus([_slot()],[chunk(SOURCE)])
    assert "Compare two plausible rival arguments" in planned[0]["learning_task"]
    assert "not merely whether one listed condition is met" in planned[0]["learning_task"]
