"""Conservative structural checks for Bloom labels in generated questions.

These checks reject clear recall disguised as higher-order thinking. They do
not replace the teacher's semantic review of an exam.
"""
import re
from difflib import SequenceMatcher

from app.schemas.question import GeneratedQuestion


# These lexical heuristics identify candidates for a separate semantic review.
# They remain rejection reasons until that review positively verifies the item.
# Structural, source-policy and Bloom failures must never be bypassed here.
LEXICAL_COVERAGE_ISSUES: frozenset[str] = frozenset({
    "LOW_EVIDENCE_STEM_COVERAGE",
    "LOW_EVIDENCE_ANSWER_COVERAGE",
    "UNRELATED_EVIDENCE_QUOTE",
})


def needs_semantic_review(issue: str | None) -> bool:
    """Whether a coverage failure needs meaning-based adjudication before acceptance."""
    return issue in LEXICAL_COVERAGE_ISSUES


def _words(value: str) -> list[str]:
    return re.findall(r"\w+", value.casefold())


_COMMON_WORDS = set(
    "một những các của cho trong trên dưới khi được bị này đó với theo là và hoặc để vào ra "
    "nào sau đây thể sẽ có không như vì cần từ việc hệ thống tiến trình thuật toán "
    "câu hỏi hãy nêu trình bày giải thích đánh giá".split()
)


def _content_words(value: str) -> set[str]:
    return {word for word in _words(value) if len(word) >= 3 and word not in _COMMON_WORDS}


_SOURCE_PREDICATE = re.compile(
    r"\b(?:là|có|gồm|bao gồm|được|giúp|gây|dẫn đến|xảy ra|khiến|quy định|"
    r"quyết định|phụ thuộc|sử dụng|mô tả|giải thích|cho phép|tăng|giảm|khi|nếu|"
    r"vì|do|nên|is|are|can|allows|causes|requires|uses|includes|consists|when|if|because)\b",
    re.IGNORECASE,
)
_STUDY_DIRECTION = re.compile(
    r"^(?:nghiên cứu chương này|sinh viên cần|mục đích|yêu cầu(?:\s*:|\s+(?:sinh viên|người học|học viên|hãy))|đứng trên lập trường|"
    r"hãy\s|trình bày\s|nêu\s|phân tích\s|gợi ý nghiên cứu)", re.IGNORECASE,
)
_TOPIC_FRAGMENT = re.compile(
    r"^(?:những|các|một số|khái quát|điều kiện|đặc điểm|nội dung|cuộc đấu tranh|"
    r"quy luật|nguyên lý|định nghĩa|khái niệm|mối quan hệ|phạm trù|ý nghĩa|lý luận chung)\b",
    re.IGNORECASE,
)
_META_ACADEMIC_TASK = re.compile(
    r"luận văn|giáo trình|sách giáo khoa|khóa học|bài giảng|chương trình giảng dạy|"
    r"khung chương trình|chương trình môn|chương trình đào tạo|"
    r"phương án giảng dạy|phương pháp giảng dạy|mục tiêu học tập|"
    r"ban biên tập|đề cương (?:chi tiết|cho chương)|dự án biên soạn", re.IGNORECASE,
)
_DOCUMENT_METADATA = re.compile(
    r"(?:tài liệu|học liệu|bài giảng|đề cương)\b.{0,120}"
    r"\b(?:phục vụ|được biên soạn|nhằm mục đích|giới thiệu)\b|"
    r"\b(?:nội dung\s+)?bài học giả lập\b", re.IGNORECASE,
)
_DOCUMENT_METADATA_QUESTION = re.compile(
    r"\b(?:tài liệu|học liệu|bài giảng|đề cương)\b.{0,150}"
    r"\b(?:được biên soạn|nhằm mục đích|phục vụ mục đích|tên gọi)\b", re.IGNORECASE,
)


def source_is_proposition(quote: str) -> bool:
    """A narrow lexical screen for statements; it does not prove factual support."""
    lines = [line.strip() for line in quote.splitlines() if line.strip()]
    if not lines:
        return False
    bullet = bool(re.match(r"^[-+•]", lines[-1]))
    body = re.sub(r"^(?:[-+•]\s*|\d+(?:\.\d+)*\.?\s*)", "", lines[-1]).strip()
    if (_STUDY_DIRECTION.search(body) or _DOCUMENT_METADATA.search(body)
            or re.match(r"^(?:chương|chapter)\b", body, re.IGNORECASE)):
        return False
    predicate = bool(_SOURCE_PREDICATE.search(body))
    if _TOPIC_FRAGMENT.search(body) and not predicate:
        return False
    return predicate or (not bullet and body.endswith(".") and len(_words(body)) >= 6)


def source_can_anchor_question(quote: str) -> bool:
    """Avoid assigning bare headings, topic lists and study directions as primary evidence."""
    return len(quote.strip()) >= 50 and source_is_proposition(quote)



def source_fact_conflict_issue(question: GeneratedQuestion) -> str | None:
    """Reject an explicitly acknowledged source error, without correcting the source.

    This catches admissions in the generated explanation, not factual errors in
    general. Functional errors described by a programming lesson are unrelated.
    """
    explanation = question.explanation.casefold()
    disputed_source = re.search(
        r"(?:nguồn|tài liệu|học liệu).{0,100}(?:lỗi đánh máy|lỗi in|ghi nhầm|ghi sai|sai mốc|nhầm mốc)"
        r"|(?:provided source|source document|teaching material).{0,100}(?:typo|misprint|factual error)",
        explanation, re.DOTALL,
    )
    historical_override = (
        "nhưng thực tế lịch sử" in explanation
        and re.search(r"tuy nhiên\s+theo\s+(?:nguồn|tài liệu|học liệu)", explanation)
    )
    return "SOURCE_FACT_CONFLICT" if disputed_source or historical_override else None


def meta_framing_issue(question: GeneratedQuestion) -> str | None:
    """Reject artificial thesis/textbook scenarios unsupported by the selected lesson."""
    if question.bloom_level not in {"Apply", "Analyze", "Evaluate", "Create"}:
        return None
    stem_terms = {match.group().casefold() for match in _META_ACADEMIC_TASK.finditer(question.stem)}
    if stem_terms and not any(term in source.evidence_quote.casefold()
                              for term in stem_terms for source in question.sources):
        return "OFF_TOPIC_META_SCENARIO"
    return None


def source_metadata_issue(question: GeneratedQuestion) -> str | None:
    if _DOCUMENT_METADATA_QUESTION.search(question.stem):
        return "SOURCE_METADATA_QUESTION"
    return None


def mcq_option_issue(question: GeneratedQuestion) -> str | None:
    """Reject repeated proposal labels that make an MCQ answer ambiguous."""
    if question.question_type != "MCQ":
        return None
    targets = [match.group(1).upper() for option in question.options
               if (match := re.match(r"^(?:đề\s+xuất|phương\s+án|giải\s+pháp|lựa\s+chọn)\s*([A-D])\b",
                                     option.text.strip(), re.IGNORECASE))]
    if len(targets) != len(set(targets)):
        return "AMBIGUOUS_OPTION_TARGET"
    return None


def source_framing_duplicate(question: GeneratedQuestion, prior: GeneratedQuestion) -> bool:
    """Catch reworded questions at the same level that reuse most evidence and framing."""
    if question.question_type != prior.question_type or question.bloom_level != prior.bloom_level:
        return False
    current_sources = {" ".join(source.evidence_quote.casefold().split()) for source in question.sources}
    prior_sources = {" ".join(source.evidence_quote.casefold().split()) for source in prior.sources}
    if not current_sources or not prior_sources:
        return False
    source_overlap = len(current_sources & prior_sources) / len(current_sources | prior_sources)
    current_stem = _content_words(question.stem)
    prior_stem = _content_words(prior.stem)
    stem_overlap = (len(current_stem & prior_stem) / len(current_stem | prior_stem)
                    if current_stem or prior_stem else 0)
    return source_overlap >= 0.5 and stem_overlap >= 0.3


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
        if len(answer_terms) >= 10 and len(answer_terms & _content_words(question.stem)) / len(answer_terms) >= 0.80:
            return "HIGH_BLOOM_ANSWER_RESTATES_STEM"

    stem = question.stem.casefold()
    if question.bloom_level == "Evaluate":
        judgment = re.search(r"đánh\s+giá|nhận\s+xét|so\s+sánh|lựa\s+chọn|chọn|quyết\s+định|nên\s+dùng|phù\s+hợp|tối\s+ưu", stem)
        critique = re.search(r"\b(?:phản\s+biện|phản\s+bác|phê\s+phán)\b", stem)
        basis = re.search(r"tiêu\s+chí|ràng\s+buộc|mục\s+tiêu|chi\s+phí|hiệu\s+năng|độ\s+trễ|độ\s+tin\s+cậy|ưu\s+tiên|khả\s+thi|tác\s+động|điều\s+kiện|so\s+với|giữa\s+hai|phương\s+án", stem)
        theory_basis = re.search(
            r"\b(?:theo|dựa\s+trên|căn\s+cứ\s+(?:vào|theo)|xét\s+(?:về|theo)|về|bảo\s+đảm|đảm\s+bảo|yêu\s+cầu)\s+"
            r"(?:nguyên\s+tắc|chuẩn\s+mực|tiêu\s+chuẩn|tính\s+nhất\s+quán|tính\s+thuyết\s+phục)\b", stem)
        criterion_label = re.search(
            r"\b(?:tiêu\s+chí|nguyên\s+tắc|chuẩn\s+mực|tiêu\s+chuẩn|tính\s+nhất\s+quán|tính\s+thuyết\s+phục)\s*:", stem)
        critique_metric = re.search(
            r"\b(?:theo|dựa\s+trên|căn\s+cứ\s+(?:vào|theo)|xét\s+(?:về|theo))\s+"
            r"(?:tiêu\s+chí|ràng\s+buộc|mục\s+tiêu|chi\s+phí|hiệu\s+năng|độ\s+trễ|độ\s+tin\s+cậy|ưu\s+tiên|khả\s+thi)\b", stem)
        if not (judgment or critique) or not (basis or theory_basis or criterion_label):
            return "EVALUATE_MISSING_DECISION_CRITERIA"
        if critique and not (theory_basis or criterion_label or critique_metric):
            # Naming a comparison/alternative is not an explicit critique criterion.
            return "EVALUATE_MISSING_DECISION_CRITERIA"
        if critique or theory_basis or criterion_label:
            # A critique verb/criterion alone does not turn recall into Evaluate.
            # Require a stated claim or actual MCQ alternatives, then let the
            # independent semantic reviewer judge the operation and reasoning.
            claims = re.finditer(
                r"\b(?:lập\s+luận|luận\s+điểm|nhận\s+định|quan\s+điểm|kết\s+luận|ý\s+kiến|đề\s+xuất)"
                r"\s*(?:[a-d1-4]\s*)?(?::|cho\s+rằng\b|rằng\b)\s*([^.!?;\n]+)", stem)
            argument = any(_SOURCE_PREDICATE.search(match.group(1)) for match in claims)
            alternatives = (question.question_type == "MCQ" and len(question.options) == 4
                            and re.search(r"phương\s+án|giải\s+pháp|đề\s+xuất|kế\s+hoạch|cách\s+tiếp\s+cận", stem))
            if not argument and not alternatives:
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
    if question.bloom_level in {"Apply", "Analyze", "Evaluate", "Create"}:
        supporting = [source_is_proposition(source.evidence_quote) for source in question.sources]
        if not any(supporting):
            return "SOURCE_ONLY_TOPIC_OUTLINE"
        if not all(supporting):
            return "SOURCE_HAS_TOPIC_OUTLINE"
    evidence = _content_words(" ".join(source.evidence_quote for source in question.sources))
    if not evidence:
        return "EVIDENCE_CONTENT_TOO_SHORT"
    stem = _content_words(question.stem.replace("___", question.answer_text))
    answer = _content_words(question.answer_text)
    if question.bloom_level in {"Apply", "Analyze", "Evaluate", "Create"} and len(question.sources) > 1:
        question_terms = stem | _content_words(question.answer_text)
        for source in question.sources:
            source_terms = _content_words(source.evidence_quote)
            if len(source_terms) >= 5 and len(source_terms & question_terms) / len(source_terms) < 0.20:
                return "UNRELATED_EVIDENCE_QUOTE"
    stem_floor = 0.50 if question.question_type == "FILL_BLANK" else 0.25 if question.bloom_level in {
        "Apply", "Analyze", "Evaluate", "Create"
    } else 0.35
    # New case entities dilute a lexical ratio even when the concept and answer
    # remain grounded. Require several shared anchors AND strong answer coverage.
    grounded_new_case = (question.bloom_level in {"Apply", "Analyze", "Evaluate", "Create"}
                         and len(stem & evidence) >= 3 and len(answer) >= 3
                         and len(answer & evidence) / len(answer) >= 0.60)
    if len(stem) >= 5 and len(stem & evidence) / len(stem) < stem_floor and not grounded_new_case:
        return "LOW_EVIDENCE_STEM_COVERAGE"
    if question.question_type != "TRUE_FALSE":
        if len(answer) >= 3 and len(answer & evidence) / len(answer) < 0.30:
            return "LOW_EVIDENCE_ANSWER_COVERAGE"
    return None
