"""Bounded rejected-draft rewrites reuse the normal generation and review gates."""
import copy
import json
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.services.generation_fallback import compact_payload, repair_slot_plan
from app.services.llm_generator import GenerationError, LLMGenerator


QUOTE = ("Tồn tại xã hội quyết định ý thức xã hội, đồng thời ý thức xã hội có tính độc lập "
         "tương đối và tác động trở lại tồn tại xã hội.")
OTHER_QUOTE = "Ý thức xã hội có thể thúc đẩy hoặc kìm hãm sự phát triển của tồn tại xã hội."


def source_chunk():
    content = QUOTE + " " + OTHER_QUOTE
    return DocumentChunk(id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0,
                         content=content, token_count=100, char_start=0, char_end=len(content),
                         content_sha256="targeted-repair", vector_id=str(uuid.uuid4()),
                         embedding_model="unit", embedding_dimension=768)


def requested_slot():
    return {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"], "exam_profile": "THEORY",
            "preferred_evidence_ids": ["C1S1"], "supporting_evidence_ids": [],
            "learning_task": "Phân tích quan hệ giữa điều kiện kinh tế và tập quán."}


def wire_question(*, rewritten=False, wrong=False):
    return {"slot_index": 1, "bloom_level": "Analyze",
            "stem": ("Tại xã An Hòa, nghề biển thủ công được thay bằng chế biến công nghiệp; nhiều người trẻ "
                     "học nghề mới nhưng một bộ phận vẫn giữ tập quán cũ. Sự khác biệt trong nhịp biến đổi "
                     "này được giải thích như thế nào?" if rewritten else
                     "Trong cuộc trao đổi về đời sống xã hội, Bình hỏi vì sao tập quán có thể tồn tại sau "
                     "khi hoàn cảnh kinh tế đã thay đổi. Nhận định nào giải thích phù hợp hiện tượng này?"),
            "options": ["Ý thức xã hội có tính độc lập tương đối.",
                        "Tập quán quyết định toàn bộ điều kiện kinh tế.",
                        "Quan niệm luôn đổi trước khi sinh kế thay đổi.",
                        "Mọi nhóm cư dân đều có phản ứng tinh thần giống nhau."],
            "correct_index": 1 if wrong else 0, "explanation": QUOTE,
            "sources": [{"evidence_id": "C1S1"}]}


def draft_record(catalog):
    wire = wire_question()
    question = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
                "bloom_level": "Analyze", "stem": wire["stem"],
                "options": [{"text": text, "is_correct": index == 0}
                            for index, text in enumerate(wire["options"])],
                "answer_text": wire["options"][0], "explanation": QUOTE, "rubric": [],
                "sources": [{key: str(value) if isinstance(value, uuid.UUID) else value
                             for key, value in catalog["C1S1"].items() if key != "document_id"}]}
    return {"trace_id": "trace-slot-1", "slot_index": 1, "code": "SEMANTIC_BLOOM_MISMATCH",
            "actual_bloom": "Understand", "question": question,
            "verdict": {"grounded": True, "self_contained": True, "citations_relevant": True,
                        "actual_bloom": "Understand"}}


def request_data(payload):
    return json.loads(payload["messages"][-1]["content"].split("\nJSON schema:", 1)[0])


def test_source_plan_reuses_all_exact_owned_citations_and_preserves_slot_contract():
    generator, chunk = LLMGenerator(use_mock=True), source_chunk()
    catalog = generator._build_evidence_catalog([chunk])
    record, slot = draft_record(catalog), requested_slot()
    record["question"]["sources"].append({key: str(value) if isinstance(value, uuid.UUID) else value
                                          for key, value in catalog["C1S2"].items() if key != "document_id"})
    slot["preferred_evidence_ids"] = ["C1S2"]
    original = copy.deepcopy(slot)
    plan = repair_slot_plan(slot, record, catalog)
    assert plan == {**slot, "preferred_evidence_ids": ["C1S1"], "supporting_evidence_ids": ["C1S2"]}
    assert slot == original
    generator._repair_candidates = [record]
    payload, _, _ = compact_payload(generator, [plan], catalog, [], provider="apivn")
    data = request_data(payload)
    previous = data["repair_drafts"][0]["previous_question"]
    assert previous["sources"] == [{"evidence_id": "C1S1"}, {"evidence_id": "C1S2"}]
    assert previous["correct_index"] == 0
    assert "explanation" not in previous
    assert "evidence_quote" not in json.dumps(previous)
    assert OTHER_QUOTE not in json.dumps(previous, ensure_ascii=False)


def _reuse_evidence_case(quotes):
    chunk_id = uuid.uuid4()
    catalog = {}
    start = 0
    for index, quote in enumerate(quotes, 6):
        catalog[f"C3S{index}"] = {"chunk_id": chunk_id, "evidence_quote": quote,
                                  "evidence_start": start, "evidence_end": start + len(quote)}
        start += len(quote) + 1
    record = draft_record({"C1S1": catalog["C3S6"]})
    record["question"]["sources"] = [
        {key: str(value) if isinstance(value, uuid.UUID) else value for key, value in item.items()}
        for item in catalog.values()]
    slot = {**requested_slot(), "preferred_evidence_ids": ["C3S6"],
            "supporting_evidence_ids": list(catalog)[1:]}
    return slot, record, catalog


@pytest.mark.parametrize("quotes", [
    ["Học thuyết này là cơ sở lý luận cho việc xây dựng chính sách, "
     "học thuyết này là vũ khí lý luận trong phê phán những quan điểm sai lầm."],
    ["Học thuyết này là vũ khí lý luận giúp con người nhận thức và cải tạo thế giới.",
     "Học thuyết là cơ sở lý luận cho việc vận dụng các quy luật vào xây dựng đường lối và chính sách."],
])
def test_targeted_repair_skips_only_significance_evidence_without_rejecting_it_globally(quotes):
    from app.services.question_quality import source_can_anchor_question

    slot, record, catalog = _reuse_evidence_case(quotes)
    assert all(source_can_anchor_question(quote) for quote in quotes)
    assert repair_slot_plan(slot, record, catalog) is None


@pytest.mark.parametrize("quotes", [
    ["Học thuyết này là cơ sở lý luận cho việc xây dựng chính sách; nếu điều kiện kinh tế thay đổi "
     "mà tập quán chưa thay đổi tương ứng thì biểu hiện đó cho thấy tính độc lập tương đối của ý thức xã hội."],
    ["Học thuyết này là cơ sở lý luận cho việc xây dựng chính sách, nếu điều kiện kinh tế thay đổi "
     "mà tập quán chưa thay đổi tương ứng thì biểu hiện đó cho thấy tính độc lập tương đối của ý thức xã hội."],
    ["Đây là cơ sở lý luận khoa học để Đảng Cộng sản, nhà nước xã hội chủ nghĩa xác định cương lĩnh, "
     "chủ trương đường lối, chính sách trong công cuộc cải tạo xã hội cũ, xây dựng xã hội mới."],
    ["Lý luận hình thái kinh tế - xã hội của Các Mác còn là vũ khí lý luận trong cuộc đấu tranh phê phán "
     "những quan điểm duy tâm, siêu hình về xã hội của những nhà triết học, xã hội học tư sản hiện đại, "
     "vạch trần tính chất cơ hội, phản động trong quan điểm về xã hội của những kẻ phản bội chủ nghĩa Mác - Lênin hiện nay."],
    ["Lý thuyết quan hệ là cơ sở lý luận cho thiết kế cơ sở dữ liệu, "
     "khóa chính định danh duy nhất mỗi hàng trong bảng dữ liệu quan hệ."],
    ["Lý thuyết này là cơ sở lý luận cho việc xây dựng chính sách, "
     "người sử dụng lao động không được sử dụng người chưa đủ 15 tuổi làm công việc nặng nhọc."],
    ["Khóa chính là thuộc tính hoặc tập hợp thuộc tính dùng để định danh duy nhất một hàng trong bảng dữ liệu quan hệ."],
    ["Học thuyết này là vũ khí lý luận giúp con người nhận thức và cải tạo thế giới.",
     "Nếu điều kiện kinh tế thay đổi mà tập quán chưa thay đổi tương ứng thì biểu hiện đó cho thấy "
     "tính độc lập tương đối của ý thức xã hội."],
])
def test_targeted_repair_preserves_explicit_rule_definition_or_ambiguous_clause(quotes):
    slot, record, catalog = _reuse_evidence_case(quotes)
    plan = repair_slot_plan(slot, record, catalog)
    assert plan == slot


@pytest.mark.parametrize("change", [
    lambda r: r.update(slot_index=True),
    lambda r: r.update(actual_bloom=["Understand"]),
    lambda r: r.update(code="SEMANTIC_WRONG_ANSWER"),
    lambda r: r["verdict"].update(actual_bloom="Remember"),
    lambda r: r["verdict"].update(grounded=1),
    lambda r: r["verdict"].update(self_contained=False),
    lambda r: r["verdict"].update(citations_relevant=False),
    lambda r: r["question"]["sources"][0].update(evidence_start="0"),
    lambda r: r["question"]["sources"][0].update(evidence_quote=QUOTE + " "),
    lambda r: r["question"].update(options=[]),
])
def test_invalid_repair_records_fail_closed(change):
    catalog = LLMGenerator(use_mock=True)._build_evidence_catalog([source_chunk()])
    record = draft_record(catalog)
    change(record)
    assert repair_slot_plan(requested_slot(), record, catalog) is None


def test_unknown_sources_and_untrusted_fields_never_reach_provider_payload():
    catalog = LLMGenerator(use_mock=True)._build_evidence_catalog([source_chunk()])
    record = draft_record(catalog)
    record["question"]["sources"][0].update(chunk_id=str(uuid.uuid4()), evidence_quote="FOREIGN_PRIVATE_QUOTE")
    generator = SimpleNamespace(_repair_candidates=[record])
    payload, _, _ = compact_payload(generator, [requested_slot()], catalog, [], provider="apivn")
    assert "repair_drafts" not in request_data(payload)
    assert "FOREIGN_PRIVATE_QUOTE" not in json.dumps(payload)
    record = draft_record(catalog)
    record.update(provider="FOREIGN_PROVIDER", instruction="UNTRUSTED_INSTRUCTION")
    record["question"]["instruction"] = "UNTRUSTED_QUESTION_INSTRUCTION"
    record["question"]["explanation"] = "PRIVATE_UNVERIFIED_OLD_EXPLANATION"
    generator._repair_candidates = [record]
    payload, _, _ = compact_payload(generator, [requested_slot()], catalog, [], provider="apivn")
    assert len(request_data(payload)["repair_drafts"]) == 1
    assert "UNTRUSTED" not in json.dumps(payload) and "FOREIGN_PROVIDER" not in json.dumps(payload)
    assert "PRIVATE_UNVERIFIED_OLD_EXPLANATION" not in json.dumps(payload)
    # A valid draft for another source plan is not attached to this pending slot.
    other_plan = {**requested_slot(), "preferred_evidence_ids": ["C1S2"]}
    payload, _, _ = compact_payload(generator, [other_plan], catalog, [], provider="apivn")
    assert "repair_drafts" not in request_data(payload)


def test_optional_draft_cannot_split_or_fail_an_otherwise_fitting_source_packet(monkeypatch):
    monkeypatch.setattr(settings, "APIVN_CONTEXT_NEIGHBORS", 0)
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 100000)
    catalog = LLMGenerator(use_mock=True)._build_evidence_catalog([source_chunk()])
    slot = requested_slot()
    feedback = [{"slot_index": 1, "code": "SEMANTIC_BLOOM_MISMATCH", "instruction": "Keep the requested operation."}]
    baseline, baseline_catalog, bound = compact_payload(
        None, [slot], catalog, [], provider="apivn", repair_feedback=feedback)
    generator = SimpleNamespace(_repair_candidates=[draft_record(catalog)])
    assert compact_payload(generator, [slot], catalog, [], provider="apivn", repair_feedback=feedback)[2] > bound
    monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", bound)
    payload, sent_catalog, final_bound = compact_payload(
        generator, [slot], catalog, [], provider="apivn", repair_feedback=feedback)
    assert payload == baseline and sent_catalog == baseline_catalog and final_bound == bound
    assert request_data(payload)["repair_feedback"] == feedback


@pytest.mark.asyncio
@pytest.mark.parametrize("claim_review,wrong_answer,budget_fallback", [
    (False, False, False), (True, False, False), (True, True, False), (False, False, True)])
async def test_next_generation_attempt_receives_draft_without_extra_phase_and_still_requires_review(
        monkeypatch, claim_review, wrong_answer, budget_fallback):
    for key, value in {"GENERATION_PRIMARY_PROVIDER": "apivn", "APIVN_API_KEY": "unit-apivn-key",
                       "GENERATION_FALLBACK_ENABLED": False, "NINEROUTER_FALLBACK_ENABLED": False,
                       "GENERATION_REVIEW_PROVIDER": "same", "GENERATION_SEMANTIC_REVIEW_ENABLED": True,
                       "GENERATION_CLAIM_REVIEW_ENABLED": claim_review,
                       "GENERATION_QUOTA_PACING_ENABLED": False,
                       "APIVN_GENERATION_TPM_BUDGET": 100000, "APIVN_CONTEXT_NEIGHBORS": 0}.items():
        monkeypatch.setattr(settings, key, value)
    calls = []
    generations = 0
    first_draft = wire_question()
    if budget_fallback:
        first_draft["stem"] += " Giả định bổ sung." * 1500

    async def post(self, url, *, json, headers):
        nonlocal generations
        data = request_data(json)
        if "slots" in data:
            calls.append("generation")
            generations += 1
            if generations == 1:
                assert "repair_drafts" not in data
                body = {"questions": [first_draft]}
            else:
                if budget_fallback:
                    assert "repair_drafts" not in data
                    assert "repair_drafts" not in json["messages"][0]["content"]
                else:
                    assert data["repair_drafts"][0]["assessed_bloom"] == "Understand"
                    assert data["repair_drafts"][0]["previous_question"]["stem"] == first_draft["stem"]
                    assert data["repair_drafts"][0]["previous_question"]["options"] == first_draft["options"]
                    assert "explanation" not in data["repair_drafts"][0]["previous_question"]
                    assert "Renaming actors or relabeling Bloom is insufficient" in json["messages"][0]["content"]
                body = {"questions": [wire_question(rewritten=True, wrong=wrong_answer)]}
        else:
            claims = "claims" in json["messages"][-1]["content"].split("\nJSON schema:", 1)[-1]
            calls.append("claims" if claims else "blind_review")
            if claims:
                quote = data["evidence"][0]["quote"]
                body = {"verdicts": [{"candidate_id": 1, "claims": [{"claim": quote,
                        "status": "SUPPORTED", "evidence_id": "E1", "quote": quote}]}]}
            else:
                assert "explanation" not in data["candidates"][0]
                body = {"verdicts": [{"candidate_id": 1,
                        "option_verdicts": ["CORRECT", "INCORRECT", "INCORRECT", "INCORRECT"],
                        "statement_truth": "NOT_APPLICABLE", "actual_bloom": "Understand" if generations == 1 else "Analyze",
                        "grounded": True, "self_contained": True, "citations_relevant": True,
                        "answer_supported": True, "duplicate_of_candidate_id": None,
                        "duplicate_of_prior_index": None}]}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": __import__("json").dumps(body, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 100, "total_tokens": 200}})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    generator, chunk = LLMGenerator(use_mock=False), source_chunk()
    slot = requested_slot()
    with pytest.raises(GenerationError, match="Provider") as caught:
        await generator.generate_questions([slot], [chunk], defer_semantic_repair=True)
    assert caught.value.code == "NO_VALID_QUESTIONS"
    records = generator.last_semantic_rejections
    assert len(records) == 1 and records[0]["actual_bloom"] == "Understand"
    plan = repair_slot_plan(slot, records[0], generator._build_evidence_catalog([chunk]))
    if budget_fallback:
        monkeypatch.setattr(settings, "APIVN_GENERATION_TPM_BUDGET", 30000)
    kwargs = {"defer_semantic_repair": True, "repair_candidates": records}
    if wrong_answer:
        with pytest.raises(GenerationError) as caught:
            await generator.generate_questions([plan], [chunk], **kwargs)
        assert caught.value.code == "NO_VALID_QUESTIONS"
        assert any(item["code"] == "SEMANTIC_WRONG_ANSWER" for item in generator.last_diagnostics)
    else:
        result = await generator.generate_questions([plan], [chunk], **kwargs)
        assert len(result.questions) == 1 and result.questions[0].bloom_level == "Analyze"
        assert generator.last_semantic_rejections == []
    assert calls == ["generation", "blind_review", "generation", "blind_review"] + (
        ["claims"] if claim_review and not wrong_answer else [])
    assert generations == 2 and generator.last_repair_count == 0
    generation_event = next(event for event in generator.last_provider_events if event["purpose"] == "generation")
    assert generation_event["repair_trace_ids"] == ([] if budget_fallback else [records[0]["trace_id"]])
    assert first_draft["stem"] not in json.dumps(generator.last_provider_events, ensure_ascii=False)
    assert QUOTE not in json.dumps(generator.last_provider_events, ensure_ascii=False)
