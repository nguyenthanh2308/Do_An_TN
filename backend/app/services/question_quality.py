"""Conservative structural checks for Bloom labels in generated questions.

These checks reject clear recall disguised as higher-order thinking. They do
not replace the teacher's semantic review of an exam.
"""
import re
from difflib import SequenceMatcher

from app.schemas.question import GeneratedQuestion


def _words(value: str) -> list[str]:
    return re.findall(r"\w+", value.casefold())


_COMMON_WORDS = set(
    "một những các của cho trong trên dưới khi được bị này đó với theo là và hoặc để vào ra "
    "nào sau đây thể sẽ có không như vì cần từ việc hệ thống tiến trình thuật toán "
    "câu hỏi hãy nêu trình bày giải thích đánh giá".split()
)


def _content_words(value: str) -> set[str]:
    return {word for word in _words(value) if len(word) >= 3 and word not in _COMMON_WORDS}


def bloom_operation_issue(question: GeneratedQuestion) -> str | None:
    if question.bloom_level == "Remember":
        return None

    # A near-verbatim statement or cloze from the source asks for recognition,
    # even when the model labels the item Understand/Analyze/Evaluate.
    filled_stem = question.stem.replace("___", question.answer_text)
    stem_words = _words(filled_stem)
    stem_text = " ".join(stem_words)
    for source in question.sources:
        source_words = _words(source.evidence_quote)
        source_text = " ".join(source_words)
        if not stem_words or not source_words:
            continue
        similarity = SequenceMatcher(None, stem_text, source_text).ratio()
        coverage = len(set(stem_words) & set(source_words)) / len(set(stem_words))
        if similarity >= 0.78 and coverage >= 0.70:
            return "SOURCE_RECALL_AS_HIGH_BLOOM"

    if question.question_type == "TRUE_FALSE" and question.bloom_level in {"Apply", "Analyze", "Evaluate", "Create"}:
        source_words = set()
        for source in question.sources:
            source_words.update(_words(source.evidence_quote))
        if stem_words and len(set(stem_words) & source_words) / len(set(stem_words)) >= 0.72:
            return "SOURCE_RECALL_AS_HIGH_BLOOM"

    if question.question_type == "MCQ" and question.bloom_level in {"Apply", "Analyze", "Evaluate", "Create"}:
        answer_terms = _content_words(question.answer_text)
        if len(answer_terms) >= 10 and len(answer_terms & _content_words(question.stem)) / len(answer_terms) >= 0.90:
            return "HIGH_BLOOM_ANSWER_RESTATES_STEM"

    stem = question.stem.casefold()
    if question.bloom_level == "Evaluate":
        judgment = re.search(r"đánh\s+giá|nhận\s+xét|so\s+sánh|lựa\s+chọn|chọn|quyết\s+định|nên\s+dùng|phù\s+hợp|tối\s+ưu", stem)
        basis = re.search(r"tiêu\s+chí|ràng\s+buộc|mục\s+tiêu|chi\s+phí|hiệu\s+năng|độ\s+trễ|độ\s+tin\s+cậy|ưu\s+tiên|khả\s+thi|tác\s+động|điều\s+kiện|so\s+với|giữa\s+hai|phương\s+án", stem)
        if not judgment or not basis:
            return "EVALUATE_MISSING_DECISION_CRITERIA"
    if question.bloom_level == "Create":
        artifact = re.search(r"thiết\s+kế|xây\s+dựng|đề\s+xuất|lập\s+kế\s+hoạch|tạo\s+ra", stem)
        constraints = re.search(r"ràng\s+buộc|yêu\s+cầu|mục\s+tiêu|điều\s+kiện|giới\s+hạn|với\s+.{3,60}?(?:tài\s+nguyên|thời\s+gian|chi\s+phí)", stem)
        if not artifact or not constraints:
            return "CREATE_MISSING_DESIGN_TASK"
    return None


def evidence_answer_issue(question: GeneratedQuestion) -> str | None:
    """A generated cloze answer must be traceable to its cited evidence."""
    if question.question_type != "FILL_BLANK":
        return None
    if re.fullmatch(r"[A-Za-z]", question.answer_text.strip()):
        return "FILL_BLANK_AMBIGUOUS_SYMBOL"
    answer = " ".join(_words(question.answer_text))
    if not answer:
        return "FILL_BLANK_ANSWER_NOT_IN_EVIDENCE"
    for source in question.sources:
        quote = " ".join(_words(source.evidence_quote))
        if f" {answer} " in f" {quote} ":
            return None
    return "FILL_BLANK_ANSWER_NOT_IN_EVIDENCE"


def evidence_coverage_issue(question: GeneratedQuestion) -> str | None:
    """Reject severe quote/question mismatch; lexical coverage is not entailment."""
    evidence = _content_words(" ".join(source.evidence_quote for source in question.sources))
    if not evidence:
        return "EVIDENCE_CONTENT_TOO_SHORT"
    stem = _content_words(question.stem.replace("___", question.answer_text))
    stem_floor = 0.50 if question.question_type == "FILL_BLANK" else 0.25 if question.bloom_level in {
        "Apply", "Analyze", "Evaluate", "Create"
    } else 0.35
    if len(stem) >= 5 and len(stem & evidence) / len(stem) < stem_floor:
        return "LOW_EVIDENCE_STEM_COVERAGE"
    if question.question_type != "TRUE_FALSE":
        answer = _content_words(question.answer_text)
        if len(answer) >= 3 and len(answer & evidence) / len(answer) < 0.30:
            return "LOW_EVIDENCE_ANSWER_COVERAGE"
    return None
