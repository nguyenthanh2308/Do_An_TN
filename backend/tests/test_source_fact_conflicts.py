"""Do not knowingly key an answer against a fact admitted in its explanation."""
import uuid
from app.services.llm_generator import LLMGenerator


def raw(explanation):
    quote = "Triết học Mác ra đời vào những năm 40 của thế kỷ XX."
    return {"slot_index":1,"question_type":"TRUE_FALSE","ability_level":"trung_binh",
            "bloom_level":"Remember","stem":"Triết học Mác ra đời vào những năm 40 của thế kỷ XIX.",
            "options":[],"answer_text":"FALSE","explanation":explanation,"rubric":[],
            "sources":[{"chunk_id":str(uuid.uuid4()),"evidence_quote":quote,"evidence_start":0,"evidence_end":len(quote)}]}


def test_explicit_source_vs_historical_truth_conflict_is_not_accepted():
    g=LLMGenerator(use_mock=True)
    text="Triết học Mác ra đời vào những năm 40 của thế kỷ XX theo tài liệu, nhưng thực tế lịch sử triết học Mác ra đời thế kỷ XIX; tuy nhiên theo nguồn được cung cấp ghi thế kỷ XX nên mệnh đề thế kỷ XIX là sai."
    slots=[{"slot_index":1,"question_type":"TRUE_FALSE","ability_level":"trung_binh","allowed_bloom_levels":["Remember","Understand"]}]
    assert g._validate_partial_output({"questions":[raw(text)]},slots,defer_lexical=True)==[]
    assert any(d["code"]=="SOURCE_FACT_CONFLICT" for d in g.last_diagnostics)


def test_explicit_typo_is_blocked_but_a_program_error_is_not_a_source_fact_conflict():
    from app.schemas.question import GeneratedQuestion
    from app.services.question_quality import source_fact_conflict_issue
    assert source_fact_conflict_issue(GeneratedQuestion.model_validate(raw("Tài liệu nguồn có lỗi đánh máy ở mốc thời gian nên không thể dùng mốc này để chấm đáp án.")))=="SOURCE_FACT_CONFLICT"
    assert source_fact_conflict_issue(GeneratedQuestion.model_validate(raw("Nguồn quy định lỗi khóa ngoại phải khiến thao tác ghi bị từ chối; dữ kiện tình huống vi phạm khóa ngoại."))) is None
    assert source_fact_conflict_issue(GeneratedQuestion.model_validate(raw("Phương án B nhầm lẫn giữa xác thực và phân quyền; nguồn phân biệt rõ hai khái niệm."))) is None
