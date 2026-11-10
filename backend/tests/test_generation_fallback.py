import asyncio
import importlib
import json

import pytest

from app.core.config import settings
from app.schemas.question import BatchGenerationOutput
from app.services.llm_generator import LLMGenerator, GenerationError, QuotaExhaustedError
from app.services.generation_fallback import strict_schema, GenerationBudget, GROQ_URL
from test_generation_reliability import sample_chunk, slots_for, raw_questions

module=importlib.import_module("app.services.generation_fallback")


@pytest.fixture(autouse=True)
def isolated_budget(monkeypatch):
    monkeypatch.setattr(settings,"GENERATION_QUOTA_PACING_ENABLED",False)
    monkeypatch.setattr(settings,"GENERATION_FALLBACK_ENABLED",True)
    monkeypatch.setattr(settings,"GROQ_API_KEY","test-groq-key")
    module.BUDGETS.clear()
    module.COOLDOWNS.clear()


def provider(monkeypatch,generator,slots,chunk,status=200,unknown=False):
    requests=[]
    output=raw_questions(generator,slots,chunk)
    for question in output:
        question["sources"]=[{"evidence_id":"UNKNOWN" if unknown else "C1S1"}]

    class Client:
        def __init__(self,**_):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*_):return False
        async def post(self,url,*,json,headers):
            requests.append((url,json,headers))
            class Response:
                status_code=status[min(len(requests)-1,len(status)-1)] if isinstance(status,list) else status
                headers={"retry-after":"2"}
                def json(self):
                    slots=json_module.loads(json["messages"][-1]["content"])["slots"]
                    ids={slot["slot_index"] for slot in slots}
                    return {"choices":[{"finish_reason":"stop","message":{"content":json_module.dumps({"questions":[q for q in output if q["slot_index"] in ids]})}}]}
            return Response()
    monkeypatch.setattr(module.httpx,"AsyncClient",Client)
    return requests


json_module=json


@pytest.mark.asyncio
async def test_primary_daily_quota_switches_to_groq_with_strict_schema(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(1),sample_chunk()
    async def failed(*_):raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    requests=provider(monkeypatch,generator,slots,chunk)
    result=await generator.generate_questions(slots,[chunk])
    assert len(result.questions)==1 and requests[0][0]==GROQ_URL
    assert requests[0][1]["response_format"]["json_schema"]["strict"] is True
    assert generator.last_question_provenance[0]["provider"]=="groq"
    assert "key=" not in requests[0][0]


@pytest.mark.asyncio
async def test_partial_primary_output_is_kept_and_only_missing_slot_falls_back(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(2),sample_chunk()
    first=generator._generate_mock_questions(slots[:1],[chunk]).questions[0]
    first.slot_index=1
    async def partial(*_):
        generator.last_stop_error=QuotaExhaustedError()
        return BatchGenerationOutput(questions=[first])
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",partial)
    requests=provider(monkeypatch,generator,slots[1:],chunk)
    result=await generator.generate_questions(slots,[chunk])
    assert [q.slot_index for q in result.questions]==[1,2]
    assert result.questions[0].stem==first.stem
    content=requests[0][1]["messages"][-1]["content"]
    assert [slot["slot_index"] for slot in json.loads(content)["slots"]] == [2]
    assert generator.last_stop_error is None


@pytest.mark.asyncio
async def test_no_key_preserves_primary_quota_error(monkeypatch):
    monkeypatch.setattr(settings,"GROQ_API_KEY","")
    generator=LLMGenerator(api_key="test-primary")
    async def failed(*_):raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    with pytest.raises(QuotaExhaustedError):
        await generator.generate_questions(slots_for(1),[sample_chunk()])


@pytest.mark.asyncio
async def test_schema_failure_does_not_trigger_unbounded_provider_switch(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    async def failed(*_):raise GenerationError("INVALID_GENERATION_JSON","test")
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    with pytest.raises(GenerationError,match="test"):
        await generator.generate_questions(slots_for(1),[sample_chunk()])


@pytest.mark.asyncio
async def test_groq_unknown_evidence_cannot_be_accepted(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(1),sample_chunk()
    async def failed(*_):raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    requests=provider(monkeypatch,generator,slots,chunk,unknown=True)
    with pytest.raises(GenerationError) as error:
        await generator.generate_questions(slots,[chunk])
    assert error.value.code == "NO_VALID_QUESTIONS"
    assert len(requests)<=2


@pytest.mark.asyncio
async def test_primary_cooldown_avoids_retrying_exhausted_daily_quota(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(1),sample_chunk()
    calls=[]
    async def failed(*_):
        calls.append(True)
        raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    provider(monkeypatch,generator,slots,chunk)
    await generator.generate_questions(slots,[chunk])
    await generator.generate_questions(slots,[chunk])
    assert len(calls)==1


def test_strict_schema_closes_all_objects_and_requires_every_property():
    schema=strict_schema({"type":"OBJECT","properties":{"x":{"type":"STRING"}}})
    assert schema=={"type":"object","properties":{"x":{"type":"string"}},"required":["x"],"additionalProperties":False}


@pytest.mark.asyncio
async def test_budget_waits_for_minute_and_refuses_oversized_request():
    now=[0.]
    waits=[]
    async def sleep(seconds):
        waits.append(seconds)
        now[0]+=seconds
    budget=GenerationBudget(2,100,clock=lambda:now[0],sleep=sleep)
    await budget.reserve(70)
    await budget.reserve(40)
    assert waits and waits[0]>=60
    with pytest.raises(GenerationError):await budget.reserve(101)


def test_groq_budget_uses_compatible_tokenizer_instead_of_counting_every_byte():
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(1),sample_chunk()
    payload,_,reservation=module.compact_payload(generator,slots,generator._build_evidence_catalog([chunk]),[])
    byte_bound=len(json.dumps(payload,ensure_ascii=False).encode("utf-8"))+256+settings.GROQ_MAX_COMPLETION_TOKENS
    assert reservation < byte_bound * .8


@pytest.mark.asyncio
async def test_missing_primary_key_can_use_configured_real_fallback_instead_of_mock(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    generator.api_key=""
    slots,chunk=slots_for(1),sample_chunk()
    requests=provider(monkeypatch,generator,slots,chunk)
    output=await generator.generate_questions(slots,[chunk])
    assert len(output.questions)==1 and len(requests)==1
    assert generator.last_question_provenance[0]["provider"]=="groq"


@pytest.mark.asyncio
async def test_primary_accepted_items_survive_transport_failure_before_fallback(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(2),sample_chunk()
    first=generator._generate_mock_questions(slots[:1],[chunk]).questions[0]
    first.slot_index=1
    async def failed(*_):
        generator._primary_accepted[1]=first
        raise GenerationError("NETWORK_ERROR","primary transport failed after accepted item")
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    provider(monkeypatch,generator,slots[1:],chunk)
    result=await generator.generate_questions(slots,[chunk])
    assert len(result.questions)==2 and result.questions[0].stem==first.stem


@pytest.mark.asyncio
async def test_groq_successes_survive_later_provider_failure(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(3),sample_chunk()
    async def failed(*_):raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    requests=provider(monkeypatch,generator,slots,chunk,status=[200,403])
    result=await generator.generate_questions(slots,[chunk])
    assert len(result.questions)==2 and len(requests)==2
    assert generator.last_stop_error.code=="PROVIDER_UNAVAILABLE"
    assert len(generator.last_question_provenance)==2


@pytest.mark.asyncio
async def test_groq_429_honors_retry_after_without_switching_keys(monkeypatch):
    generator=LLMGenerator(api_key="test-primary")
    slots,chunk=slots_for(1),sample_chunk()
    async def failed(*_):raise QuotaExhaustedError()
    waits=[]
    async def sleep(seconds):waits.append(seconds)
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    monkeypatch.setattr(module.asyncio,"sleep",sleep)
    requests=provider(monkeypatch,generator,slots,chunk,status=[429,200])
    result=await generator.generate_questions(slots,[chunk])
    assert len(result.questions)==1 and waits==[2]
    assert requests[0][2]==requests[1][2]


@pytest.mark.asyncio
async def test_checkpoint_records_actual_fallback_model(monkeypatch,clean_tables,create_test_teacher,db_session):
    import uuid
    from app.models.document import Document
    from app.models.job import GenerationJob
    from app.services.chroma import RetrievedCandidate
    from app.services.verifier import EvidenceVerifier
    runner=importlib.import_module("app.services.job_runner")
    document=Document(id=uuid.uuid4(),owner_id=create_test_teacher.id,title="Fallback QA",file_type="txt",
                      file_path="synthetic",file_size_bytes=300,content_sha256=str(uuid.uuid4()),status="READY")
    chunk=sample_chunk(document.id)
    config={"document_id":str(document.id),"question_count":1,"ability_distribution":{"trung_binh":100,"kha":0,"gioi":0},"question_types":["MCQ"]}
    db_session.add(document)
    await db_session.flush()
    db_session.add(chunk)
    job=GenerationJob(id=uuid.uuid4(),owner_id=create_test_teacher.id,document_id=document.id,
                      idempotency_key=str(uuid.uuid4()),requested_count=1,provider_model="primary",
                      request_config=config,request_hash=runner.compute_request_hash(config))
    db_session.add(job)
    await db_session.commit()
    async def retrieve(**_):return [RetrievedCandidate(chunk.id,0,chunk.content,.9,{})]
    monkeypatch.setattr(runner.broad_retriever,"retrieve_broad_context",retrieve)
    generator=LLMGenerator(api_key="test-primary")
    async def failed(*_):raise QuotaExhaustedError()
    monkeypatch.setattr(generator,"_call_gemini_api_with_retry",failed)
    provider(monkeypatch,generator,slots_for(1),chunk)
    class Verifier(EvidenceVerifier):
        async def check_duplicate_questions(self,*_):return [False]
    await runner.execute_generation_job(job.id,create_test_teacher.id,generator,Verifier())
    await db_session.refresh(job)
    assert job.status=="SUCCEEDED" and job.provider_model=="openai/gpt-oss-120b"
    assert job.checkpoint_json["question_provenance"][0]["provider"]=="groq"
    assert "test-groq-key" not in json.dumps(job.checkpoint_json)
