import uuid
import re
from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict

# Allowed Enums per SRS v1.4 and SYSTEM_ARCHITECTURE v1.3
QuestionType = Literal["MCQ", "TRUE_FALSE", "FILL_BLANK", "ESSAY"]
AbilityLevel = Literal["trung_binh", "kha", "gioi"]
BloomLevel = Literal["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]

BLOOM_MAPPING: Dict[AbilityLevel, List[BloomLevel]] = {
    "trung_binh": ["Remember", "Understand"],
    "kha": ["Apply", "Analyze"],
    "gioi": ["Evaluate", "Create"],
}


# Only student-facing text is checked here. Evidence and explanations stay in
# the teacher's review view and must never be used as missing exam context.
_EXTERNAL_MATERIAL = re.compile(
    r"\b(?:theo|trong|dựa\s+(?:vào|trên|theo)|căn\s+cứ\s+(?:vào|theo))\s+"
    r"(?:nội\s+dung\s+)?(?:tài\s+liệu|học\s+liệu|bài\s+giảng|giáo\s+trình|đề\s+cương)\b"
    r"|\b(?:according\s+to|based\s+on|in)\s+(?:the\s+)?(?:provided\s+)?"
    r"(?:source|document|lecture|course\s+material)\b",
    re.IGNORECASE,
)
_MISSING_REFERENCE = re.compile(
    r"\b(?:hình|bảng|sơ\s+đồ|biểu\s+đồ)\s+"
    r"(?:(?:ở|bên)\s+)?(?:trên|dưới|đây)\b"
    r"|\b(?:evidence[_\s-]?id|chunk[_\s-]?id|C\d+S\d+)\b",
    re.IGNORECASE,
)
_VI_PASSAGE = r"(?:đoạn\s+(?:văn|trích(?:\s+dẫn)?)|trích\s+(?:đoạn|dẫn))"
_EN_PASSAGE = r"(?:text|passage|excerpt)"
_PASSAGE_REFERENCE = re.compile(
    rf"\b(?:theo|trong|dựa\s+(?:vào|trên|theo)|căn\s+cứ\s+(?:vào|theo))\s+{_VI_PASSAGE}\b"
    rf"|\b(?:đoạn|{_VI_PASSAGE})\s+(?:(?:ở|bên)\s+)?(?:trên|dưới|đây)\b"
    rf"|\b(?:according\s+to|based\s+on|in)\s+(?:the\s+)?(?:(?:cited|provided|referenced)\s+)?"
    rf"{_EN_PASSAGE}\b(?!\s+(?:string|box|field|file)\b)"
    r"|\b(?:được\s+nêu|được\s+đề\s+cập|đã\s+trình\s+bày)\s+trong\s+nội\s+dung\s+đã\s+học\b"
    rf"|\b(?:following\s+{_EN_PASSAGE}|{_EN_PASSAGE}\s+(?:above|below))\b",
    re.IGNORECASE,
)
_PRINTED_PASSAGE = re.compile(
    rf"\b(?:(?:đoạn|{_VI_PASSAGE})\s+(?:sau(?:\s+đây)?|dưới\s+đây)"
    rf"|following\s+{_EN_PASSAGE}|{_EN_PASSAGE}\s+below)\s*:\s*"
    r'(?:“[^”]+”|"[^"]+"|(?!theo\b|according\s+to\b|based\s+on\b)\S[^?\n]*[.!](?=\s|$))',
    re.IGNORECASE,
)


def closed_book_violation(stem: str, options: List[str] | None = None) -> bool:
    """Detect explicit references to material absent from the student paper.

    This lexical gate cannot prove a question is answerable; the teacher must
    still check its meaning and factual correctness before approval.
    """
    printed_passage = _PRINTED_PASSAGE.search(stem)
    return any(
        _EXTERNAL_MATERIAL.search(text) or _MISSING_REFERENCE.search(text)
        or (not printed_passage and _PASSAGE_REFERENCE.search(text))
        for text in [stem, *(options or [])]
    )


class QuestionSourceItem(BaseModel):
    chunk_id: uuid.UUID
    evidence_quote: str = Field(..., min_length=1)
    evidence_start: int = Field(..., ge=0)
    evidence_end: int = Field(..., ge=1)

    @model_validator(mode="after")
    def validate_offsets(self):
        if self.evidence_end <= self.evidence_start:
            raise ValueError("evidence_end phải lớn hơn evidence_start.")
        if not self.evidence_quote.strip():
            raise ValueError("evidence_quote không được để trống sau khi loại bỏ khoảng trắng.")
        return self


class OptionItem(BaseModel):
    text: str = Field(..., min_length=1)
    is_correct: bool


class CriterionItem(BaseModel):
    description: str = Field(..., min_length=1)
    points: float = Field(..., gt=0)


class GeneratedQuestion(BaseModel):
    # Internal generation correlation; public exam responses use the DB question id.
    slot_index: Optional[int] = Field(default=None, ge=1)
    question_type: QuestionType
    ability_level: AbilityLevel
    bloom_level: BloomLevel
    stem: str = Field(..., min_length=1)
    options: List[OptionItem] = Field(default_factory=list)
    answer_text: str = Field(..., min_length=1)
    explanation: str = Field(..., min_length=1)
    rubric: List[CriterionItem] = Field(default_factory=list)
    sources: List[QuestionSourceItem] = Field(..., min_length=1)

    @field_validator("stem", "answer_text", "explanation")
    @classmethod
    def validate_non_empty_stripped(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Trường văn bản không được rỗng sau khi loại bỏ khoảng trắng.")
        return v

    @model_validator(mode="after")
    def validate_question_rules(self):
        if closed_book_violation(self.stem, [option.text for option in self.options]):
            raise ValueError("Câu hỏi thi đóng tham chiếu học liệu/chứng cứ không có trên đề.")
        if self.question_type != "FILL_BLANK" and ("___" in self.stem or re.search(r"\bđiền\s+(?:vào\s+)?(?:chỗ\s+trống|khuyết|từ\s+còn\s+thiếu)\b", self.stem, re.IGNORECASE)):
            raise ValueError("Đề mới không chấp nhận câu hỏi dạng điền khuyết, kể cả khi gắn nhãn khác.")
        # 1. Validate ability_level vs bloom_level
        allowed_blooms = BLOOM_MAPPING.get(self.ability_level, [])
        if self.bloom_level not in allowed_blooms:
            raise ValueError(
                f"Mức Bloom '{self.bloom_level}' không hợp lệ cho mức năng lực '{self.ability_level}'. "
                f"Các mức Bloom cho phép: {allowed_blooms}."
            )

        # 2. Type-specific rules
        if self.question_type == "MCQ":
            if len(self.options) != 4:
                raise ValueError("Câu hỏi trắc nghiệm (MCQ) phải có đúng 4 phương án lựa chọn.")
            option_texts = [opt.text.strip().lower() for opt in self.options]
            if len(set(option_texts)) != 4:
                raise ValueError("4 phương án trắc nghiệm phải có nội dung khác nhau.")
            correct_opts = [opt for opt in self.options if opt.is_correct]
            if len(correct_opts) != 1:
                raise ValueError(
                    f"Câu hỏi trắc nghiệm phải có đúng 1 đáp án đúng (hiện có {len(correct_opts)})."
                )
            if self.answer_text.strip() != correct_opts[0].text.strip():
                raise ValueError("answer_text phải trùng khớp với nội dung của phương án đúng.")

        elif self.question_type == "TRUE_FALSE":
            if len(self.options) != 0:
                raise ValueError("Câu hỏi Đúng/Sai (TRUE_FALSE) không được có options.")
            norm_ans = self.answer_text.strip().upper()
            if norm_ans not in ["TRUE", "FALSE"]:
                raise ValueError("Đáp án của câu TRUE_FALSE phải là 'TRUE' hoặc 'FALSE'.")
            self.answer_text = norm_ans

        elif self.question_type == "FILL_BLANK":
            if len(self.options) != 0:
                raise ValueError("Câu hỏi Điền khuyết (FILL_BLANK) không được có options.")
            if "___" not in self.stem:
                raise ValueError("Phần dẫn câu điền khuyết phải chứa đúng một ký hiệu chỗ trống '___'.")
            if self.stem.count("___") != 1:
                raise ValueError("Phần dẫn câu điền khuyết chỉ được chứa duy nhất 1 chỗ trống '___'.")

        elif self.question_type == "ESSAY":
            if len(self.options) != 0:
                raise ValueError("Câu hỏi Tự luận (ESSAY) không được có options.")
            if len(self.rubric) < 1:
                raise ValueError("Câu hỏi Tự luận phải có ít nhất 1 tiêu chí chấm điểm trong rubric.")

        return self


class BatchGenerationOutput(BaseModel):
    questions: List[GeneratedQuestion] = Field(default_factory=list, max_length=50)


def allocate_questions_by_matrix(
    total_questions: int,
    ability_distribution: Dict[str, int],
    question_types: List[str],
) -> List[Dict[str, Any]]:
    """Calculates question slots using Largest Remainder Method (Hamilton-Hare).

    Distributes question types evenly in the order requested.
    """
    if total_questions <= 0 or total_questions > 50:
        raise ValueError("Số lượng câu hỏi phải nằm trong khoảng 1 đến 50.")

    levels: List[AbilityLevel] = ["trung_binh", "kha", "gioi"]
    total_pct = sum(ability_distribution.get(lvl, 0) for lvl in levels)
    if total_pct != 100:
        raise ValueError(f"Tổng tỷ lệ 3 mức năng lực phải bằng 100% (hiện tại: {total_pct}%).")

    if not question_types:
        raise ValueError("Danh sách dạng câu hỏi không được để trống.")

    # 1. Largest Remainder Method for ability levels
    exact_counts = {lvl: (total_questions * ability_distribution.get(lvl, 0)) / 100.0 for lvl in levels}
    integer_counts = {lvl: int(exact_counts[lvl]) for lvl in levels}
    remainders = {lvl: exact_counts[lvl] - integer_counts[lvl] for lvl in levels}

    allocated = sum(integer_counts.values())
    unallocated = total_questions - allocated

    # Sort levels by remainder descending, tie-breaking order: trung_binh -> kha -> gioi
    order_priority = {"trung_binh": 0, "kha": 1, "gioi": 2}
    sorted_levels = sorted(
        levels,
        key=lambda lvl: (-remainders[lvl], order_priority[lvl]),
    )

    for i in range(unallocated):
        lvl = sorted_levels[i]
        integer_counts[lvl] += 1

    # 2. Build ordered slot list
    slots: List[Dict[str, Any]] = []
    slot_index = 1
    type_idx = 0

    for lvl in levels:
        count = integer_counts[lvl]
        for _ in range(count):
            q_type = question_types[type_idx % len(question_types)]
            slots.append({
                "slot_index": slot_index,
                "ability_level": lvl,
                "question_type": q_type,
                "allowed_bloom_levels": BLOOM_MAPPING[lvl],
            })
            slot_index += 1
            type_idx += 1

    return slots
