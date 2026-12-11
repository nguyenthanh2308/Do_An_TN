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
REASONING_CONTRACT = (
    "Inference audit: a quoted benefit or positive association is not a necessary or sufficient condition. "
    "Do not reverse an implication, infer a certain decrease from removing one contributing factor, or infer "
    "legal invalidity, a sanction or loss of status from a prohibition or practical difficulty alone. "
    "A premise needed to decide the answer must be in the case; a governing rule, threshold, exception or "
    "definition must be in the cited evidence. Not yet punished does not mean no liability. "
    "Unequal bargaining power or refusal of a conditional offer alone does not establish coercion; "
    "a case about forced consent must print the act that defeats voluntary choice. "
    "Do not turn a broad generic definition into the complete definition of a narrower category. "
    "Avoid current-law or present-day claims when the source version is unknown. "
    "For Bloom strip decorative names and settings: recognizing a printed conclusion is Remember/Understand. "
    "Apply must actually use a learned rule on discriminating new facts; Analyze must derive a relation not "
    "already stated in the case. Evaluate must critique a NEW argument under an explicit criterion, identify "
    "its decisive assumption or limit, or weigh feasible alternatives with explicit trade-offs; selecting "
    "the only permitted action is just Apply. Do not reuse the source example with renamed people."
)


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
    r"quyết định|phụ thuộc|sử dụng|mô tả|giải thích|cho phép|đem lại|vạch rõ|tăng|giảm|khi|nếu|"
    r"vì|do|nên|is|are|can|allows|causes|requires|uses|includes|consists|when|if|because)\b",
    re.IGNORECASE,
)
_STUDY_DIRECTION = re.compile(
    r"^(?:nghiên cứu chương này|sinh viên cần|mục đích|mục\s+tiêu\s*:|"
    r"(?:chăm\s+chỉ|trách\s+nhiệm|giải\s+quyết\s+vấn\s+đề\s+và\s+sáng\s+tạo|tích\s+hợp[^:]*)\s*:|"
    r"(?:xác\s+định|nhận\s+biết|nêu|trình\s+bày)\s+được\b|"
    r"(?:HS|học\s+sinh)\s+|GV\s+(?:yêu\s+cầu|hỏi|giao\s+nhiệm\s+vụ)\b|"
    r"(?:đại\s+diện\s+nhóm|nhóm\s+khác|cả\s+lớp)\b|"
    r"yêu cầu(?:\s*:|\s+(?:sinh viên|người học|học viên|hãy))|đứng trên lập trường|"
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
    r"\b(?:tài\s*liệu|học\s*liệu|bài\s*giảng|đề\s*cương|giáo\s*trình|học\s*phần)\b.{0,150}"
    r"\b(?:được biên soạn|nhằm mục đích|phục vụ mục đích|tên gọi|gồm bao nhiêu|mấy chương|tín chỉ|góp ý|xuất bản)\b", re.IGNORECASE,
)
_EDITORIAL_METADATA = re.compile(
    r"(?:lOMoARcPSD|studocu|downloaded\s+by)"
    r"|\b(?:lời\s*(?:nói\s*đầu|mở\s*đầu|cảm\s*ơn|giới\s*thiệu)|mục\s*lục)\b"
    r"|\b(?:\d+\s+tín\s+chỉ|học\s+phần|giáo\s*trình|bài\s*giảng|tài\s*liệu)\b.{0,120}\b(?:gồm|không\s+tránh\s+khỏi|thiếu\s*sót|góp\s*ý|biên\s*soạn|tín\s*chỉ|cung\s*cấp|trang\s*bị|kết\s*cấu|chương\s+\d+|hợp\s+phần)\b"
    r"|\b(?:học\s*phần\s*này|môn\s*học\s*này|chương\s*này|giáo\s*trình\s*này)\s*(?:sẽ\s*)?(?:giúp|trang\s*bị|yêu\s*cầu)\s*(?:cho\s*)?(?:người\s*học|sinh\s*viên)\b"
    r"|\b(?:giúp\s*(?:người\s*học|sinh\s*viên)\s*(?:nâng\s*cao\s*nhận\s*thức|lý\s*giải))\b"
    r"|\bchương\s+\d+:\s*.+?chương\s+\d+:\s*"
    r"|\b(?:chương\s+sau\s+trong\s+hợp\s+phần|các\s+nội\s+dung\s+được\s+đề\s+cập\s+trong\s+chương)\b"
    r"|\b(?:góp\s*ý\s*xin\s*gửi|bộ\s*môn\b.{0,60}\btrường\s+đại\s*học|khoa\b.{0,60}\btrường\s+đại\s*học)\b"
    r"|\bchương\s+trình\s+(?:môn\s*học|giảng\s*dạy|đào\s*tạo)\b"
    r"|\b(?:những\s+)?môn\s*khoa\s*học\s*pháp\s*lý\b"
    r"|\bkhóa\s*luận|luận\s*văn\b",
    re.IGNORECASE | re.DOTALL,
)
_CHAPTER_CONTENT_METADATA = re.compile(
    r"\bchương\s+(?:\d+|[ivx]+)\b.{0,50}\b(?:đề\s+cập|giới\s+thiệu|trình\s+bày|bao\s+gồm)\b"
    r".{0,70}\b(?:nội\s+dung|vấn\s+đề|chủ\s+đề)\b", re.IGNORECASE | re.DOTALL,
)
_CONTEXT_DEPENDENT_SOURCE = re.compile(
    r"^\s*(?:(?:trong|với|từ)\s+(?:bối\s+cảnh|điều\s+kiện|tình\s+huống)\s+(?:ấy|này|đó)\b"
    r"|(?:vai\s+trò|chức\s+năng|nhiệm\s+vụ|quyền\s+hạn|đặc\s+điểm|tính\s+chất|quan\s+điểm)\s+(?:này|ấy|đó)\b)",
    re.IGNORECASE,
)
_QUESTION_LIKE_PROPOSITION = re.compile(
    r"\?|\b(?:tại\s+sao|vì\s+sao|như\s+thế\s+nào|bao\s+nhiêu|là\s+gì)\b",
    re.IGNORECASE,
)


def normalize_fast_stem(stem: str) -> str:
    """Remove only a redundant source-intro clause; all content gates still follow."""
    remainder = re.sub(r"^\s*Theo\s+(?:nội\s+dung\s+(?:đã\s+(?:học|nêu)|được\s+(?:trích\s+dẫn|đề\s+cập))|tài\s+liệu)\s*,\s*", "", stem, flags=re.IGNORECASE)
    if remainder != stem and len(remainder.split()) >= 6 and "?" in remainder:
        return remainder[:1].upper() + remainder[1:]
    return stem


def source_is_proposition(quote: str) -> bool:
    """A narrow lexical screen for statements; it does not prove factual support."""
    lines = [line.strip() for line in quote.splitlines() if line.strip()]
    if not lines:
        return False
    bullet = bool(re.match(r"^[-+•]", lines[-1]))
    body = re.sub(r"^(?:\|\s*|[-+•]\s*|\d+(?:\.\d+)*\.?\s*)+", "", lines[-1]).strip()
    if (_STUDY_DIRECTION.search(body) or _DOCUMENT_METADATA.search(body)
            or re.match(r"^(?:chương|chapter)\b", body, re.IGNORECASE)):
        return False
    predicate = bool(_SOURCE_PREDICATE.search(body))
    if _TOPIC_FRAGMENT.search(body) and not predicate:
        return False
    return predicate or (not bullet and body.endswith(".") and len(_words(body)) >= 6)


def source_is_complete_proposition(quote: str) -> bool:
    """Reject truncated lines and lesson outlines even if they contain a predicate word."""
    body = quote.strip()
    if (_QUESTION_LIKE_PROPOSITION.search(body) or _EDITORIAL_METADATA.search(body)
            or _CHAPTER_CONTENT_METADATA.search(body)):
        return False
    clean = re.sub(r"^(?:[-+•*]\s*|\d+(?:\.\d+)*[.)]?\s*)+", "", body).strip()
    if clean and clean[0].islower():
        return False
    if re.search(r"\blà\s+(?:một|các|những)\s+(?:quá\s+trình|hệ\s+thống|mối\s+quan\s+hệ)\s*$",
                 clean, re.IGNORECASE):
        return False
    if re.match(r"^(?:biện\s+chứng\s+(?:của|giữa)|sản\s+xuất\s+vật\s+chất\s*-\s*cơ\s+sở\s+của)\b",
                clean, re.IGNORECASE) and not re.search(
                    r"\b(?:là|có|quyết\s+định|tác\s+động|phản\s+ánh|quy\s+định)\b", clean,
                    re.IGNORECASE):
        return False
    if re.match(r"^(?:khẳng\s+định\s+vai\s+trò|nắm\s+được|hiểu\s+được|"
                r"biết\s+vận\s+dụng|nhận\s+thức\s+được)\b", clean, re.IGNORECASE):
        return False
    heading = re.match(r"^\s*(?:\d+[.)]?\s*)?(?:vai\s+trò|những\s+vấn\s+đề|"
                       r"sự\s+tác\s+động\s+qua\s+lại|mối\s+quan\s+hệ)\b", body, re.IGNORECASE)
    return (source_is_proposition(quote)
            and not re.match(r"^(?:\d+\s+)?(?:xem\s*:|tham\s+khảo\s*:)", body, re.IGNORECASE)
            and not re.search(r"(?:\bnxb\.|\bnhà\s+xuất\s+bản\b|\bchủ\s+biên\b|"
                              r"\btạp\s+chí\s+nhà\s+nước\s+và\s+pháp\s+luật\b)", body, re.IGNORECASE)
            and not re.search(r"\b(?:và|hoặc|của|để|theo|trong|với)\s*$", body, re.IGNORECASE)
            and not (heading and not re.search(r"\b(?:là|có|gồm|bao\s+gồm|quy\s+định|dẫn\s+đến|"
                                                   r"phụ\s+thuộc|tác\s+động)\b", body, re.IGNORECASE))
            and not re.match(r"^\s*(?:\d+[.)]?\s*)?(?:hiểu\s+biết|thấy\s+rõ|nắm\s+vững|trình\s+bày|phân\s+tích|"
                             r"giải\s+thích|so\s+sánh|đánh\s+giá|vận\s+dụng)\b", body, re.IGNORECASE))


def source_can_anchor_question(quote: str) -> bool:
    """Assign only substantial complete facts as primary evidence."""
    return (len(quote.strip()) >= 50 and source_is_complete_proposition(quote)
            and not _CONTEXT_DEPENDENT_SOURCE.search(quote))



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
    if (_DOCUMENT_METADATA_QUESTION.search(question.stem)
            or _CHAPTER_CONTENT_METADATA.search(question.stem)):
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
        # A classification item cannot test application when its stem already
        # names the very legal category selected by the correct option. This
        # happened in real 15/20-question papers despite the semantic judge.
        answer_label = question.answer_text.split(",", 1)[0].strip().rstrip(".")
        category = re.fullmatch(
            r"(?:vi\s+phạm|(?:(?:phải\s+)?chịu\s+)?trách\s+nhiệm(?:\s+pháp\s+lý)?)\s+"
            r"(hành\s+chính|kỷ\s+luật|hình\s+sự|dân\s+sự)", answer_label, re.IGNORECASE)
        # Capacity is a legitimate case premise, not the classification or sanction being asked for.
        classification_stem = re.sub(
            r"\bnăng\s+lực\s+trách\s+nhiệm\s+(?:hành\s+chính|kỷ\s+luật|hình\s+sự|dân\s+sự)\b",
            "", question.stem, flags=re.IGNORECASE)
        if (category and (
                (re.search(r"\bloại\s+(?:vi\s+phạm|trách\s+nhiệm(?:\s+pháp\s+lý)?)\b", classification_stem, re.IGNORECASE)
                 and re.search(r"\b" + re.escape(category.group(1)) + r"\b",
                               classification_stem, re.IGNORECASE))
                or (re.search(r"\b" + re.escape(category.group(0)) + r"\b",
                              classification_stem, re.IGNORECASE)
                    and re.search(r"\b(?:loại\s+(?:vi\s+phạm|trách\s+nhiệm(?:\s+pháp\s+lý)?)|(?:hành\s+vi|việc)\s+.{0,80}?(?:là\s+gì|"
                                  r"được\s+xác\s+định\s+là\s+gì)|thuộc\s+loại\s+nào)\b",
                                  classification_stem, re.IGNORECASE)))):
            return "HIGH_BLOOM_ANSWER_RESTATES_STEM"
        if category and re.search(r"\b(?:thuộc\s+loại\s+(?:vi\s+phạm\s+)?nào|loại\s+(?:vi\s+phạm|trách\s+nhiệm(?:\s+pháp\s+lý)?))\b",
                                  classification_stem, re.IGNORECASE):
            named_outcome = re.search(r"\b(?:bị|chịu)\s+(?:xử\s+phạt|xử\s+lý|trách\s+nhiệm)\s+"
                                      + re.escape(category.group(1)) + r"\b", classification_stem, re.IGNORECASE)
            if (named_outcome and not re.search(r"\bkhông(?:\s+phải)?\s*$",
                                                classification_stem[:named_outcome.start()], re.IGNORECASE)):
                return "HIGH_BLOOM_ANSWER_RESTATES_STEM"
        if re.search(r"liên\s+quan\s+(?:trực\s+tiếp\s+)?đến\s+(?:nội\s+dung|khái\s+niệm|"
                     r"vấn\s+đề)\s+nào\b", question.stem, re.IGNORECASE):
            return "SOURCE_RECALL_AS_HIGH_BLOOM"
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
    if all(_CONTEXT_DEPENDENT_SOURCE.search(source.evidence_quote) for source in question.sources):
        return "SOURCE_ONLY_TOPIC_OUTLINE"
    supporting = [source_is_complete_proposition(source.evidence_quote) for source in question.sources]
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
