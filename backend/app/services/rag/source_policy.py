"""Restrict generation to lesson prose, preserving immutable chunk offsets.

Chapter/review detection is conservative and text based, not an OCR or pedagogical classifier.
Apply to the full document before retrieval so a review section crossing chunks stays excluded.
"""
import re

CHAPTER = re.compile(r"(?m)^\s*(?:CHƯƠNG|CHAPTER)\s+(\d+)[.:]?\s*([^\n]*)")
REVIEW = re.compile(
    r"(?im)^\s*(?:\d+(?:\.\d+)*\.?\s*)?"
    r"(?:câu hỏi ôn tập(?:\s+và bài tập)?|bài tập(?:\s+ôn tập)?|review questions|exercises)\s*[:.]?\s*$")


SOURCE_POLICY_VERSION = "study-guide-declarative-2026-11-17-v6"
SOURCE_POLICY_SUMMARY = {
    "review_default": "excluded",
    "study_guide_exception": "declarative prose only after an explicit Gợi ý nghiên cứu heading",
    "questions_options_answer_keys": "excluded, including subsequent answer paragraphs",
    "lesson_plan_student_answers_and_objectives": "excluded by line; teacher explanations remain eligible",
    "answer_block_reset": "next explicit study-guide heading or new chapter",
    "document_isolation": True,
}

_STUDY_GUIDE = re.compile(r"gợi\s+ý\s+nghiên\s+cứu\s*[:.]?", re.IGNORECASE)
_ANSWER_LABEL = re.compile(
    r"^(?:đáp\s*án(?:\s+mẫu)?|lời\s*giải|gợi\s*ý\s*trả\s*lời|trả\s*lời|answer(?:\s+key)?|solution)\b",
    re.IGNORECASE,
)
_IMPERATIVE = re.compile(
    r"(?:^|[.!;:–—]\s*)(?:hãy|nêu|trình\s+bày|phân\s+tích|giải\s+thích|so\s+sánh|chứng\s+minh|đánh\s+giá|"
    r"làm\s+rõ|phân\s+biệt|cho\s+ví\s+dụ|chọn|điền|kể\s+tên|liệt\s+kê|vận\s+dụng|xác\s+định|tính\s+toán|explain|analy[sz]e|describe|compare|define|list|state|discuss|choose|select|calculate|prove|identify)\b",
    re.IGNORECASE,
)
_QUESTION_MARKER = re.compile(
    r"\?|\b(?:là\s+gì|tại\s+sao|vì\s+sao|như\s+thế\s+nào|bao\s+nhiêu|nào\s+sau\s+đây|đúng\s+hay\s+sai)\b",
    re.IGNORECASE,
)
_QUESTION_LABEL = re.compile(r"^(?:câu\s*(?:hỏi|\d+)|question(?:\s+\d+)?)\b", re.IGNORECASE)
_TF_ASSESSMENT_FOOTER = re.compile(
    r"(?:^|[.!?;:(]\s*)(?:đúng\s*/\s*sai|true\s*/\s*false)\s*[).!?]?\s*$", re.IGNORECASE,
)
_OPTION_LABEL = re.compile(r"^[A-D][.):]", re.IGNORECASE)
_INLINE_ANSWER_LABEL = re.compile(
    r"(?<!\w)(?:đáp\s*án(?:\s+mẫu)?|lời\s*giải|gợi\s*ý\s*trả\s*lời|trả\s*lời|answer(?:\s+key)?|solution)"
    r"\s*(?::|[-–—]\s*(?=(?:[A-D]|TRUE|FALSE|ĐÚNG|SAI|\d+)\b))",
    re.IGNORECASE,
)
_INLINE_OPTION_LABEL = re.compile(r"(?<!\w)([A-D])[.):]\s*\S", re.IGNORECASE)
_LIST_START = re.compile(r"^\s*(?:[-+*•]\s*|\d+(?:\.\d+)*[.)]?\s+)")
_DECLARATIVE_PREDICATE = re.compile(
    r"\b(?:là|có|gồm|bao\s+gồm|bao\s+hàm|được|giúp|gây|dẫn\s+đến|xảy\s+ra|khiến|"
    r"quy\s+định|quyết\s+định|phụ\s+thuộc|sử\s+dụng|mô\s+tả|giải\s+thích|cho\s+phép|"
    r"tăng|giảm|tồn\s+tại|mang\s+tính|diễn\s+ra|phản\s+ánh|tác\s+động|biểu\s+hiện|"
    r"đối\s+lập\s+với|khác\s+với|tạo\s+ra|làm\s+thay\s+đổi|chuyển\s+hóa|chuyển\s+hoá|định\s+danh|tham\s+chiếu|"
    r"is|are|causes|requires|uses|includes|consists|allows)\b",
    re.IGNORECASE,
)

_LESSON_PLAN_SAMPLE = re.compile(
    r"(?im)^[ \t|]*(?:[-+*•][ \t]*)?(?:HS|học\s+sinh)[ \t]+[^\n]*(?:\n|$)"
    r"|^[ \t|]*(?:[-+*•][ \t]*)?(?:đại\s+diện\s+nhóm|nhóm\s+khác|cả\s+lớp)\b[^\n]*(?:\n|$)"
    r"|^[ \t|]*(?:[-+*•][ \t]*)?GV[ \t]+(?:yêu\s+cầu|hỏi|giao\s+nhiệm\s+vụ)\b[^\n]*(?:\n|$)"
    r"|^[ \t|]*(?:[-+*•][ \t]*)?(?:mục\s+tiêu|chăm\s+chỉ|trách\s+nhiệm|"
    r"giải\s+quyết\s+vấn\s+đề\s+và\s+sáng\s+tạo|tích\s+hợp[^:\n]*)\s*:[^\n]*(?:\n|$)"
)
# DOCX tables can flatten a teacher activity and a student sample answer onto
# one line, separated by a pipe. The line-start pattern above misses that case.
_INLINE_STUDENT_SAMPLE = re.compile(
    r"\|[ \t]*(?:[-+*•][ \t]*)?(?:HS|học\s+sinh|đại\s+diện\s+nhóm|nhóm\s+khác|cả\s+lớp)\b[^|\n]*",
    re.IGNORECASE,
)
_LEARNING_OUTCOME = re.compile(
    r"(?im)^[ \t|]*(?:[-+*•][ \t]*)?"
    r"(?:kể|nêu|trình\s+bày|nhận\s+xét(?:\s+và\s+giải\s+thích)?|mô\s+tả|"
    r"xác\s+định|phân\s+tích|giải\s+thích|so\s+sánh|vận\s+dụng|"
    r"đưa\s+ra|chỉ\s+ra|hiểu|biết)\s+được\b[^\n]*(?:\n|$)"
)
_TEACHER_EXPLANATION_PREFIX = re.compile(
    r"(?im)^[ \t|]*(?:[-+*•][ \t]*)?(?:sau\s+khi\s+HS\s+trình\s+bày,\s*)?"
    r"GV\s+(?:chốt|mở\s+rộng|nhấn\s+mạnh|kết\s+luận\s+hoạt\s+động)\s*:\s*"
)


def _line_body(line):
    return re.sub(r"^(?:(?:[-+*•]\s*)|(?:\d+(?:\.\d+)*[.)]?\s+))+", "", line.strip())


def _forbidden_study_line(line):
    body = _line_body(line)
    return bool(_ANSWER_LABEL.search(body) or _OPTION_LABEL.search(body) or _QUESTION_LABEL.search(body)
                or _IMPERATIVE.search(body) or _QUESTION_MARKER.search(body) or _TF_ASSESSMENT_FOOTER.search(body)
                or REVIEW.fullmatch(body))


def _declarative_units(text, left, right):
    """Keep prose wrapping while separating list facts and unknown headings."""
    units, begin, previous = [], left, ""
    for match in re.finditer(r"[^\n]*(?:\n|$)", text[left:right]):
        raw = match.group()
        if not raw:
            continue
        position = left + match.start()
        if position > begin and (_LIST_START.search(raw) or previous.rstrip().endswith((".", ";", "!", ":"))):
            units.append((begin, position))
            begin = position
        previous = raw
    units.append((begin, right))
    result = []
    for begin, end in units:
        raw = text[begin:end]
        start = begin + len(raw) - len(raw.lstrip())
        stop = end - len(raw) + len(raw.rstrip())
        quote = text[start:stop]
        body = _line_body(quote)
        predicates = [match for match in _DECLARATIVE_PREDICATE.finditer(body)
                      if not re.search(r"\b(?:sự|việc|để|khả\s+năng)\s*$", body[:match.start()], re.IGNORECASE)]
        # A bare predicate or nominalized outline is not a complete explanation.
        if (quote and not quote.endswith(":") and any(
                re.search(r"[^\W\d_]", body[:match.start()], re.UNICODE) for match in predicates)):
            result.append((start, stop))
    return result


def _study_explanation_ranges(text, left, right):
    allowed, active = [], False

    def finish(begin, end):
        nonlocal active
        if begin is None or begin >= end:
            return
        # Check every line before selecting units: a final factual line cannot
        # launder a question, option or answer label elsewhere in the paragraph.
        paragraph = text[begin:end]
        option_labels = {label.upper() for label in _INLINE_OPTION_LABEL.findall(paragraph)}
        if (any(_forbidden_study_line(line) for line in paragraph.splitlines())
                or _INLINE_ANSWER_LABEL.search(paragraph) or _TF_ASSESSMENT_FOOTER.search(paragraph.strip())
                or len(option_labels) >= 2):
            active = False
        elif active:
            allowed.extend(_declarative_units(text, begin, end))

    for block in re.finditer(r"\S.*?(?=\n[ \t]*\n|\Z)", text[left:right], re.DOTALL):
        start, end = left + block.start(), left + block.end()
        begin = None
        for line in re.finditer(r"[^\n]*(?:\n|$)", text[start:end]):
            raw = line.group()
            if not raw:
                continue
            position = start + line.start()
            if _STUDY_GUIDE.fullmatch(_line_body(raw)):
                finish(begin, position)
                begin = None
                active = True
            elif begin is None:
                begin = position
        finish(begin, end)
    return allowed


def analyze_sources(chunks):
    """Analyze local offsets independently for each document before merging policy."""
    groups = {}
    for chunk in chunks:
        groups.setdefault(getattr(chunk, "document_id", None), []).append(chunk)
    policy = {}
    multiple = len(groups) > 1
    for document_id, document_chunks in groups.items():
        local = _analyze_document_sources(document_chunks)
        for item in local.values():
            item["local_chapter_id"] = item["chapter_id"]
            if document_id is not None:
                item["document_id"] = str(document_id)
            if multiple:
                item["chapter_id"] = f"{document_id or 'legacy'}:{item['chapter_id']}"
        policy.update(local)
    return policy


def _analyze_document_sources(chunks):
    ordered = sorted(chunks, key=lambda chunk: chunk.chunk_index)
    if not ordered:
        return {}
    size = max(chunk.char_start + len(chunk.content) for chunk in ordered)
    text_chars = [" "] * size
    for chunk in ordered:
        text_chars[chunk.char_start:chunk.char_start + len(chunk.content)] = chunk.content
    text = "".join(text_chars)
    chapters, seen = [], set()
    for match in CHAPTER.finditer(text):
        if re.search(r"\.{3,}", match.group()) or match.group(1) in seen:
            continue
        seen.add(match.group(1))
        chapters.append((match.start(), match.group(1), match.group().strip()))
    excluded, study_explanations = [], []
    if chapters and re.search(r"mục lục|table of contents|lời\s*(?:nói\s*đầu|mở\s*đầu|giới\s*thiệu|cảm\s*ơn)|chủ\s*biên|giáo\s*trình\b.{0,60}\bgồm", text[:chapters[0][0]], re.I):
        excluded.append((0, chapters[0][0]))
    for match in REVIEW.finditer(text):
        end = next((position for position, _, _ in chapters if position > match.start()), size)
        excluded.append((match.start(), end))
        study_explanations.extend(_study_explanation_ranges(text, match.start(), end))
    # Lesson plans often embed expected student replies outside a review section.
    # Keep the teacher's actual explanation, but never treat a sample reply or
    # activity objective as independent subject knowledge.
    lesson_samples = [(match.start(), match.end()) for pattern in (
        _LESSON_PLAN_SAMPLE, _INLINE_STUDENT_SAMPLE, _LEARNING_OUTCOME)
                      for match in pattern.finditer(text)]
    teacher_prefixes = [(match.start(), match.end()) for match in _TEACHER_EXPLANATION_PREFIX.finditer(text)]
    policy = {}
    for chunk in ordered:
        begin, end = chunk.char_start, chunk.char_start + len(chunk.content)
        ranges = [(begin, end)]
        for left, right in excluded:
            updated = []
            for a, b in ranges:
                if right <= a or left >= b:
                    updated.append((a, b))
                else:
                    if a < left:
                        updated.append((a, left))
                    if right < b:
                        updated.append((right, b))
            ranges = updated
        ranges.extend((max(begin, left), min(end, right)) for left, right in study_explanations
                      if left < end and right > begin)
        for left, right in lesson_samples + teacher_prefixes:
            updated = []
            for a, b in ranges:
                if right <= a or left >= b:
                    updated.append((a, b))
                else:
                    if a < left:
                        updated.append((a, left))
                    if right < b:
                        updated.append((right, b))
            ranges = updated
        merged = []
        for left, right in sorted(ranges):
            if not text[left:right].strip():
                continue
            if merged and left <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], right))
            else:
                merged.append((left, right))
        ranges = merged
        center = (ranges[0][0] + ranges[0][1]) // 2 if ranges else begin
        chapter = next(((number, title) for position, number, title in reversed(chapters)
                        if position <= center), ("unclassified", ""))
        policy[chunk.id] = {
            "generation_allowed_ranges": [(a - begin, b - begin) for a, b in ranges],
            "chapter_id": chapter[0], "chapter_title": chapter[1],
        }
    return policy
