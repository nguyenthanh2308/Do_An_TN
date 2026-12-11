import uuid
import pytest
from app.schemas.job import CreateGenerationJobRequest, canonical_generation_config
from app.schemas.question import BatchGenerationOutput, GeneratedQuestion
from app.services import job_runner as runner, semantic_verifier
from app.services.llm_generator import GenerationError
from test_generation_parallelism import generation_job, STEMS


def test_fast_mode_uses_explicit_moderate_matrix():
    request = CreateGenerationJobRequest(document_id=uuid.uuid4(), question_count=5,
        ability_distribution={"trung_binh":40,"kha":40,"gioi":20},question_types=["MCQ"],generation_mode="FAST")
    assert request.ability_distribution == {"trung_binh":50,"kha":30,"gioi":20}
    assert request.generation_mode == "FAST"
    assert canonical_generation_config(request.model_dump(mode="json"))["generation_mode"] == "FAST"


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["success", "reject", "unavailable", "cancel"])
async def test_fast_wave_reviews_all_groups_before_returning(monkeypatch, generation_job, scenario):
    job,chunks,_=generation_job
    generator=runner.LLMGenerator()
    generator.exam_profile="THEORY"
    seen=[]
    async def generate(self, slots, defer_semantic_review=False, **kwargs):
        assert defer_semantic_review
        self.last_provider_call_count=1
        self.last_provider_events=[{"provider":"apivn","purpose":"generation"}]
        if scenario=="cancel": job.cancel_requested_at=job.created_at
        questions=[]
        for slot in slots:
            index=slot["slot_index"];chunk=chunks[index-1]
            questions.append(GeneratedQuestion(slot_index=index,question_type="TRUE_FALSE",ability_level="trung_binh",bloom_level="Remember",stem=STEMS[index-1],answer_text="TRUE",explanation="Nguồn chứng minh trực tiếp mệnh đề.",sources=[{"chunk_id":chunk.id,"evidence_start":0,"evidence_end":len(chunk.content),"evidence_quote":chunk.content}]))
        return BatchGenerationOutput(questions=questions)
    async def review(self, candidates, slots, provider, existing_stems):
        seen.append([q.slot_index for q in candidates])
        self.last_provider_call_count=2
        self.last_provider_events=[{"provider":"apivn","purpose":"semantic_review"}]*2
        if scenario=="unavailable":raise GenerationError("SEMANTIC_REVIEW_PROVIDER_ERROR","Test failure")
        return ([q for q in candidates if scenario!="reject" or q.slot_index!=2],
                [{"slot_index":2,"code":"SEMANTIC_WRONG_ANSWER"}] if scenario=="reject" else [])
    monkeypatch.setattr(runner.LLMGenerator,"generate_questions",generate)
    monkeypatch.setattr(semantic_verifier,"verify_candidates",review)
    slots=[{"slot_index":i,"question_type":"TRUE_FALSE","ability_level":"trung_binh","allowed_bloom_levels":["Remember","Understand"]} for i in [1,2,3]]
    result=await runner._generate_wave(generator,[slots[:2],slots[2:]],chunks,"vi",[],{},combined_review=True,job_id=job.id)
    accepted=[q.slot_index for _,qs,_ in result for q in qs]
    assert seen==([] if scenario=="cancel" else [[1,2,3]])
    assert accepted==({"success":[1,2,3],"reject":[1,3],"unavailable":[],"cancel":[]}[scenario])
    assert sum(g.last_provider_call_count for g,_,_ in result)==(2 if scenario=="cancel" else 4)
    if scenario=="reject":assert any(d.get("code")=="SEMANTIC_WRONG_ANSWER" for g,_,_ in result for d in g.last_diagnostics)
    if scenario=="unavailable":assert any(error is not None for _,_,error in result)


@pytest.mark.asyncio
async def test_deferred_transport_does_not_call_reviewer_or_fallback(monkeypatch):
    import httpx,json
    from app.core.config import settings
    from app.services import generation_fallback as fallback
    from test_generation_semantic_gate import chunk,slot,mcq,provider_response
    monkeypatch.setattr(settings,"GENERATION_PRIMARY_PROVIDER","apivn")
    monkeypatch.setattr(settings,"APIVN_API_KEY","fake-apivn-key")
    monkeypatch.setattr(settings,"GENERATION_SEMANTIC_REVIEW_ENABLED",True)
    monkeypatch.setattr(settings,"GENERATION_FALLBACK_ENABLED",True)
    monkeypatch.setattr(settings,"GENERATION_QUOTA_PACING_ENABLED",False)
    fallback.COOLDOWNS.clear()
    calls=[]
    async def post(self,url,**kwargs):
        calls.append(url)
        return provider_response(kwargs["json"],{"questions":[mcq()]})
    async def no_review(*args,**kwargs):raise AssertionError("per-group review was not deferred")
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setattr(semantic_verifier,"verify_candidates",no_review)
    generator=runner.LLMGenerator();generator.exam_profile="THEORY"
    output=await generator.generate_questions([slot()],[chunk()],defer_semantic_review=True)
    assert len(output.questions)==1
    assert calls==[fallback.APIVN_URL]


def test_standard_mode_preserves_custom_matrix_and_invalid_mode_rejected():
    from pydantic import ValidationError
    kwargs=dict(document_id=uuid.uuid4(),question_count=5,ability_distribution={"trung_binh":40,"kha":40,"gioi":20},question_types=["MCQ"])
    assert CreateGenerationJobRequest(**kwargs).ability_distribution==kwargs["ability_distribution"]
    with pytest.raises(ValidationError):CreateGenerationJobRequest(**kwargs,generation_mode="INVALID")


@pytest.mark.parametrize("prefix", ["Theo nội dung được trích dẫn, ", "Theo nội dung được đề cập, ", "Theo tài liệu, "])
def test_fast_normalizes_only_redundant_source_intro(prefix):
    from app.services.question_quality import normalize_fast_stem
    body="khóa chính định danh đối tượng nào trong bảng dữ liệu quan hệ?"
    assert normalize_fast_stem(prefix+body)=="Khóa chính định danh đối tượng nào trong bảng dữ liệu quan hệ?"
    assert normalize_fast_stem("Theo Điều 3, quyền này được quy định thế nào?")=="Theo Điều 3, quyền này được quy định thế nào?"
    assert normalize_fast_stem("Dựa vào đoạn trích sau, hãy chọn kết luận đúng?")=="Dựa vào đoạn trích sau, hãy chọn kết luận đúng?"
    assert normalize_fast_stem("Theo tài liệu, bảng trên nói gì?")=="Theo tài liệu, bảng trên nói gì?"


@pytest.mark.parametrize("kind", ["MCQ", "TRUE_FALSE"])
def test_apivn_mcq_truth_metadata_normalization_preserves_answer_gates(kind):
    from types import SimpleNamespace
    from app.services.semantic_verifier import normalize_mcq_review_wire
    from test_generation_semantic_gate import verdict
    row=verdict(kind=kind,statement_truth="TRUE")
    raw={"verdicts":[row]}
    result=normalize_mcq_review_wire(raw,[SimpleNamespace(question_type=kind)])
    assert result["verdicts"][0]["statement_truth"]==("NOT_APPLICABLE" if kind=="MCQ" else "TRUE")
    assert raw["verdicts"][0]["statement_truth"]=="TRUE"
    assert result["verdicts"][0]["option_verdicts"]==row["option_verdicts"]
    malformed={"verdicts":[{**row,"answer_supported":"yes"}]}
    assert normalize_mcq_review_wire(malformed,[SimpleNamespace(question_type=kind)])==malformed
    ambiguous={"verdicts":[{**row,"statement_truth":"UNKNOWN"}]}
    assert normalize_mcq_review_wire(ambiguous,[SimpleNamespace(question_type=kind)])==ambiguous


@pytest.mark.parametrize("changes,code", [
    ({"grounded":False},"SEMANTIC_UNSUPPORTED_ANSWER"),
    ({"self_contained":False},"SEMANTIC_MISSING_CASE_CONTEXT"),
    ({"option_verdicts":["INCORRECT","CORRECT","INCORRECT","INCORRECT"]},"SEMANTIC_WRONG_ANSWER"),
    ({"option_verdicts":["UNKNOWN","INCORRECT","INCORRECT","INCORRECT"]},"SEMANTIC_UNSUPPORTED_ANSWER"),
    ({"actual_bloom":"Evaluate"},"SEMANTIC_BLOOM_MISMATCH"),
    ({"duplicate_of_candidate_id":1},"SEMANTIC_REVIEW_INVALID_VERDICT"),
])
def test_mcq_adapter_never_bypasses_content_gate(changes,code):
    from test_semantic_verifier import question,slot_for,verdict
    from app.services.semantic_verifier import normalize_mcq_review_wire,review_verdicts
    candidate=question();raw={"verdicts":[verdict(statement_truth="TRUE",**changes)]}
    normalized=normalize_mcq_review_wire(raw,[candidate])
    accepted,diagnostics=review_verdicts(normalized,[candidate],[slot_for(candidate)])
    assert not accepted and diagnostics[0]["code"]==code


def test_mcq_metadata_adapter_accepts_only_correct_independent_answer():
    from test_semantic_verifier import question,slot_for,verdict
    from app.services.semantic_verifier import normalize_mcq_review_wire,review_verdicts
    candidate=question();normalized=normalize_mcq_review_wire({"verdicts":[verdict(statement_truth="TRUE")]},[candidate])
    accepted,diagnostics=review_verdicts(normalized,[candidate],[slot_for(candidate)])
    assert accepted==[candidate] and not diagnostics


def test_apivn_mcq_only_review_schema_does_not_modify_shared_schema():
    import json
    from test_semantic_verifier import question
    from app.services.semantic_verifier import build_review_payload,REVIEW_SCHEMA
    payload,_=build_review_payload([question()],"apivn")
    wire=json.loads(payload["messages"][-1]["content"].split("\nJSON schema: ",1)[1])
    props=wire["properties"]["verdicts"]["items"]["properties"]
    assert props["statement_truth"]["enum"]==["NOT_APPLICABLE"]
    assert props["option_verdicts"]["minItems"]==4
    assert "TRUE" in REVIEW_SCHEMA["properties"]["verdicts"]["items"]["properties"]["statement_truth"]["enum"]



def test_chapter_topic_list_is_not_subject_knowledge():
    from app.services.question_quality import source_can_anchor_question,source_metadata_issue
    from test_semantic_verifier import question
    quote="Nghiên cứu về quan hệ pháp luật, Chương 4 đề cập các nội dung pháp lý cơ bản có liên quan gồm: Khái niệm chung về quan hệ pháp luật; Cấu thành quan hệ pháp luật và Sự kiện pháp lý."
    assert not source_can_anchor_question(quote)
    candidate=question().model_copy(update={"stem":"Chương 4 đề cập các nội dung pháp lý cơ bản nào?"})
    assert source_metadata_issue(candidate)=="SOURCE_METADATA_QUESTION"
    assert source_can_anchor_question("Người lao động không được làm việc tại nơi thiếu thiết bị bảo hộ theo quy định về an toàn lao động.")


@pytest.mark.parametrize("quote", [
    "Vai trò này của Chủ tịch nước theo Hiến pháp năm 2013 được quy định khá cụ thể tại Khoản 5 Điều 88 Hiến pháp năm 2013.",
    "Trong bối cảnh ấy, khía cạnh giai cấp của pháp luật tuy tiếp tục được khẳng định, nhưng khía cạnh xã hội được coi trọng hơn.",
])
def test_context_dependent_quote_cannot_be_only_question_anchor(quote):
    from app.services.question_quality import source_can_anchor_question,evidence_coverage_issue
    from test_semantic_verifier import question
    assert not source_can_anchor_question(quote)
    q=question();source=q.sources[0].model_copy(update={"evidence_quote":quote,"evidence_end":len(quote)})
    q=q.model_copy(update={"sources":[source]})
    assert evidence_coverage_issue(q)=="SOURCE_ONLY_TOPIC_OUTLINE"
    assert source_can_anchor_question("Chủ tịch nước là người đứng đầu Nhà nước, thay mặt nước về đối nội và đối ngoại theo quy định được giảng dạy.")


def test_vague_group_reference_requires_visible_context():
    from app.schemas.question import closed_book_violation
    assert closed_book_violation("Theo quan điểm của các chính trị gia được nêu trong nội dung đã học, pháp luật được xem là gì?")
    assert not closed_book_violation("Theo quan điểm của Augustine, pháp luật được xem là gì?")



@pytest.mark.parametrize("explanation", ["Phương án C là hệ quả đúng khi đối chiếu định nghĩa.", "Đáp án đúng là C.", "Đáp án được chọn là C.", "The correct answer is C."])
def test_option_shuffle_preserves_explicit_explanation_letter_references(explanation):
    from test_semantic_verifier import question
    q=question()
    original=[q.options[1],q.options[2],q.options[0],q.options[3]]
    q=q.model_copy(update={"options":original,"explanation":explanation})
    assert runner._ordered_mcq_options(q,0)==original
    plain=q.model_copy(update={"explanation":"Đáp án được chứng minh bởi nguồn; không có ký hiệu phương án."})
    assert runner._ordered_mcq_options(plain,0)[0].is_correct


def test_fast_batches_reduce_calls_without_changing_slot_bloom():
    slots=[{"slot_index":i+1,"ability_level":a,"allowed_bloom_levels":[b]} for i,(a,b) in enumerate(
        [("trung_binh","Remember")]*10+[("kha","Apply")]*6+[("gioi","Evaluate")]*4)]
    original=[dict(slot) for slot in slots]
    batches=runner._generation_batches(slots,4,apivn=True,fast=True)
    assert [len(batch) for batch in batches]==[4,4,2,3,3,2,2]
    assert [slot for batch in batches for slot in batch]==original
    assert slots==original
    assert [len(b) for b in runner._generation_batches(slots,4,apivn=True,fast=False)]==[4,4,2,2,2,2,1,1,1,1]


def test_reasoning_checks_reach_generation_blind_and_claim_prompts():
    from app.services.question_quality import REASONING_CONTRACT
    from app.services.generation_fallback import compact_payload
    from test_generation_token_budget import _planned
    from test_semantic_verifier import question
    from types import SimpleNamespace
    slots,catalog=_planned(1)
    slots[0].update(ability_level="gioi",allowed_bloom_levels=["Evaluate"],exam_profile="THEORY")
    payload,_,_=compact_payload(SimpleNamespace(exam_profile="THEORY",_defer_wave_review=True),slots,catalog,[],provider="apivn")
    assert REASONING_CONTRACT in payload["messages"][0]["content"]
    for claims in [False,True]:
        payload,_=semantic_verifier.build_review_payload([question()],"apivn",claims=claims)
        assert REASONING_CONTRACT in payload["messages"][0]["content"]
    assert "SECRET_TEACHER_EXPLANATION" not in semantic_verifier.build_review_payload([question()],"apivn")[0]["messages"][1]["content"]


@pytest.mark.parametrize("count,expected_gioi",[(5,1),(10,2),(15,3),(20,4)])
def test_fast_trial_sizes_retain_gioi_slots(count,expected_gioi):
    request=CreateGenerationJobRequest(document_id=uuid.uuid4(),question_count=count,
        ability_distribution={"trung_binh":50,"kha":30,"gioi":20},question_types=["MCQ"],generation_mode="FAST")
    slots=runner.allocate_questions_by_matrix(count,request.ability_distribution,request.question_types)
    assert len(slots)==count
    assert sum(s["ability_level"]=="gioi" for s in slots)==expected_gioi
    assert all("Evaluate" in s["allowed_bloom_levels"] for s in slots if s["ability_level"]=="gioi")


def test_classification_cannot_claim_apply_when_stem_already_names_sanction_category():
    from test_semantic_verifier import question
    from app.services.question_quality import bloom_operation_issue
    q=question().model_copy(update={"ability_level":"kha","bloom_level":"Apply",
       "stem":"B có lỗi, hành vi không là tội phạm và theo quy định bị xử phạt hành chính. Hành vi của B thuộc loại nào?",
       "answer_text":"Vi phạm hành chính, vì hội đủ các dấu hiệu trong tình huống."})
    assert bloom_operation_issue(q)=="HIGH_BLOOM_ANSWER_RESTATES_STEM"
    q=q.model_copy(update={"stem":"B có lỗi, làm trái quy định quản lý trật tự xây dựng; hành vi không phải tội phạm. Hành vi của B thuộc loại vi phạm nào?"})
    assert bloom_operation_issue(q) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("verdict_ok",[True,False])
async def test_complete_question_in_truncated_response_still_requires_semantic_gate(monkeypatch,verdict_ok):
    import json,httpx
    from app.core.config import settings
    from app.services import generation_fallback as fallback
    from test_generation_semantic_gate import chunk,slot,mcq,verdict
    monkeypatch.setattr(settings,"GENERATION_PRIMARY_PROVIDER","apivn")
    monkeypatch.setattr(settings,"APIVN_API_KEY","fake-apivn-key")
    monkeypatch.setattr(settings,"GENERATION_SEMANTIC_REVIEW_ENABLED",True)
    monkeypatch.setattr(settings,"GENERATION_QUOTA_PACING_ENABLED",False)
    fallback.COOLDOWNS.clear()
    seen=[]
    async def post(self,url,**kwargs):
        return httpx.Response(200,json={"choices":[{"finish_reason":"length","message":{"content":'{"questions":['+json.dumps(mcq(),ensure_ascii=False)+',{"slot_index":'}}]},request=httpx.Request("POST",url))
    async def judge(gen,candidates,slots,provider,**kwargs):
        seen.extend(candidates)
        return semantic_verifier.review_verdicts({"verdicts":[verdict(grounded=verdict_ok)]},candidates,slots)
    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setattr(semantic_verifier,"verify_candidates",judge)
    generator=runner.LLMGenerator();generator.exam_profile="THEORY"
    if verdict_ok:
        result=await generator.generate_questions([slot()],[chunk()])
        assert len(result.questions)==1
        assert generator.last_provider_call_count==1
    else:
        with pytest.raises(GenerationError):await generator.generate_questions([slot()],[chunk()])
    assert seen


def test_prefix_parser_never_accepts_incomplete_object_or_unknown_root():
    from app.services.generation_fallback import parse_complete_question_prefix
    assert parse_complete_question_prefix('{"questions":[{"stem":"text, } [ escaped \\"quote\\"","slot_index":1}, {"stem":') is not None
    assert parse_complete_question_prefix('{"questions":[{"stem":') is None
    assert parse_complete_question_prefix('{"untrusted":[{"stem":"complete"}],"questions":[') is None


def test_apivn_requests_bound_gateway_reasoning_effort():
    from app.services.generation_fallback import compact_payload
    from test_generation_token_budget import _planned
    from test_semantic_verifier import question
    slots,catalog=_planned(1)
    generation,_,_=compact_payload(None,slots,catalog,[],provider="apivn")
    for payload in [generation,*[semantic_verifier.build_review_payload([question()],"apivn",claims=claim)[0] for claim in [False,True]]]:
        assert payload["thinking"]=={"type":"disabled"}
        assert payload["reasoning_effort"]=="low"


def test_capacity_premise_alone_does_not_reveal_the_violation_class():
    from test_semantic_verifier import question
    from app.services.question_quality import bloom_operation_issue
    q=question().model_copy(update={"ability_level":"kha","bloom_level":"Apply",
       "stem":"D có năng lực trách nhiệm hành chính. D có lỗi khi xây nhà sai giấy phép, xâm phạm quy tắc quản lý nhà nước; tình huống xác định hành vi không phải tội phạm. Hành vi của D thuộc loại vi phạm nào?",
       "answer_text":"Vi phạm hành chính, vì thỏa mãn các điều kiện trong định nghĩa."})
    assert bloom_operation_issue(q) is None


@pytest.mark.parametrize("explanation",["Chỉ phương án đầu đúng vì đáp ứng điều kiện.","Phương án thứ nhất là đúng.","Đáp án 1 là đúng.","The first option is correct."])
def test_option_shuffle_preserves_ordinal_references(explanation):
    from test_semantic_verifier import question
    q=question().model_copy(update={"explanation":explanation})
    assert q.options[0].is_correct
    assert runner._ordered_mcq_options(q,2)==q.options


def test_named_sanction_leaks_liability_label_but_capacity_does_not():
    from test_semantic_verifier import question
    from app.services.question_quality import bloom_operation_issue
    q=question().model_copy(update={"ability_level":"kha","bloom_level":"Apply",
        "stem":"D có năng lực trách nhiệm hành chính, vi phạm quy tắc quản lý nhà nước và pháp luật quy định phải bị xử phạt hành chính. D phải chịu loại trách nhiệm pháp lý nào?",
        "answer_text":"Chịu trách nhiệm hành chính."})
    assert bloom_operation_issue(q)=="HIGH_BLOOM_ANSWER_RESTATES_STEM"
    q=q.model_copy(update={"stem":"D có năng lực trách nhiệm kỷ luật, do vô ý vi phạm nội quy công ty mà D phụ thuộc. Hành vi không xâm phạm quản lý nhà nước. D chịu loại trách nhiệm nào?","answer_text":"Trách nhiệm kỷ luật, vì thỏa mãn các dấu hiệu đã học."})
    assert bloom_operation_issue(q) is None
