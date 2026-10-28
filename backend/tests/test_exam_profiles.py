"""New exam jobs reject cloze and carry the selected subject profile to both providers."""
import uuid

import pytest
from pydantic import ValidationError

from app.schemas.job import CreateGenerationJobRequest
from app.schemas.question import GeneratedQuestion, allocate_questions_by_matrix
from app.services.generation_fallback import compact_payload
from app.services.llm_generator import LLMGenerator, GENERATION_RESPONSE_SCHEMA


def request(**changes):
    data = {
        "document_id": uuid.uuid4(),
        "question_count": 6,
        "ability_distribution": {"trung_binh": 40, "kha": 40, "gioi": 20},
        "question_types": ["MCQ"],
        **changes,
    }
    return CreateGenerationJobRequest.model_validate(data)


def test_profile_defaults_to_balanced_and_rejects_unknown_value():
    assert request().exam_profile == "BALANCED"
    assert request(exam_profile="THEORY").exam_profile == "THEORY"
    with pytest.raises(ValidationError):
        request(exam_profile="UNKNOWN")


def test_new_jobs_reject_fill_blank_and_keep_four_choice_mcq():
    with pytest.raises(ValidationError):
        request(question_types=["MCQ", "FILL_BLANK"])
    assert "FILL_BLANK" not in GENERATION_RESPONSE_SCHEMA["properties"]["questions"]["items"]["properties"]["question_type"]["enum"]
    slots = allocate_questions_by_matrix(6, request().ability_distribution, ["MCQ"])
    assert [slot["ability_level"] for slot in slots] == ["trung_binh"] * 3 + ["kha"] * 2 + ["gioi"]


def test_mcq_with_cloze_stem_is_rejected_even_when_type_is_mcq():
    source = {"chunk_id": uuid.uuid4(), "evidence_quote": "Hệ điều hành quản lý tài nguyên máy tính.", "evidence_start": 0, "evidence_end": 38}
    base = {"question_type": "MCQ", "ability_level": "trung_binh", "bloom_level": "Remember",
            "stem": "Điền vào chỗ trống: ___ quản lý tài nguyên máy tính.",
            "options": [{"text": text, "is_correct": index == 0} for index, text in enumerate(["Hệ điều hành", "Trình duyệt", "Bộ nguồn", "Màn hình"])],
            "answer_text": "Hệ điều hành", "explanation": "Căn cứ vào học liệu.", "sources": [source]}
    with pytest.raises(ValidationError):
        GeneratedQuestion.model_validate(base)


def test_groq_payload_uses_theory_guidance_without_bank_questions():
    from test_generation_reliability import sample_chunk
    chunk = sample_chunk()
    generator = LLMGenerator(api_key="test-only")
    slots = allocate_questions_by_matrix(1, {"trung_binh": 100, "kha": 0, "gioi": 0}, ["MCQ"])
    slots[0]["exam_profile"] = "THEORY"
    payload, _, _ = compact_payload(generator, slots, generator._build_evidence_catalog([chunk]), [])
    prompt = payload["messages"][0]["content"]
    assert "Theory-heavy course" in prompt
    assert "Never write fill-in-the-blank" in prompt
    assert "FILL_BLANK" not in str(payload["response_format"])
