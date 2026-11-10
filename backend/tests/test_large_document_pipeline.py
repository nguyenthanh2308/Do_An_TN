"""Regression tests for the 185-page OS.pdf ingestion and source policy failures."""
import importlib
import asyncio
from pathlib import Path
import uuid

import pytest
from sqlalchemy import select

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.services.ai_client import AIClient, AIClientError
from app.services.chroma import RetrievedCandidate
from app.services.ingestion import run_ingestion_pipeline
from app.services.llm_generator import LLMGenerator
from app.services.rag.budget import TokenBudgetManager
from app.services.rag.planner import TopicPlanner
from app.services.rag.source_policy import analyze_sources
from app.services.verifier import EvidenceVerifier
from types import SimpleNamespace

ai_module=importlib.import_module("app.services.ai_client")


class Response:
    def __init__(self,status,body=None,headers=None):
        self.status_code=status
        self.body=body or {}
        self.headers=headers or {}
        self.text="rate limit" if status==429 else ""

    def json(self):
        return self.body


def install_embedding_provider(monkeypatch, responder):
    calls=[]

    class Client:
        def __init__(self,**_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self,*_):
            return False

        async def post(self,url,*,json,headers):
            calls.append((url,json,headers))
            return responder(len(calls),json)

    monkeypatch.setattr(ai_module.httpx,"AsyncClient",Client)
    return calls


def vectors_for(payload):
    count=len(payload.get("requests",[payload]))
    vector=[1.0]+[0.0]*767
    return Response(200,{"embeddings":[{"values":vector} for _ in range(count)],"embedding":{"values":vector}})


@pytest.mark.asyncio
async def test_embedding_uses_synchronous_batch_and_persistent_cache(monkeypatch,tmp_path):
    calls=install_embedding_provider(monkeypatch,lambda _,payload:vectors_for(payload))
    first=AIClient(api_key="fake-key")
    first.cache_dir=tmp_path
    assert len(await first.get_embeddings_batch(["alpha","beta"]))==2
    assert len(calls)==1
    assert calls[0][0].endswith(":batchEmbedContents")
    second=AIClient(api_key="fake-key")
    second.cache_dir=tmp_path
    assert len(await second.get_embeddings_batch(["beta","alpha"]))==2
    assert len(calls)==1
    assert "key=" not in calls[0][0]


@pytest.mark.asyncio
async def test_embedding_429_obeys_retry_after(monkeypatch,tmp_path):
    calls=install_embedding_provider(monkeypatch,lambda attempt,payload:
                                     Response(429,headers={"Retry-After":"2"}) if attempt==1 else vectors_for(payload))
    waits=[]

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(asyncio,"sleep",sleep)
    client=AIClient(api_key="fake-key")
    client.cache_dir=tmp_path
    result=await client.get_embeddings_batch(["retry"])
    assert len(result[0])==768
    assert len(calls)==2 and waits[0]>=2


@pytest.mark.asyncio
async def test_successful_embedding_batches_survive_later_failure(monkeypatch,tmp_path):
    calls=install_embedding_provider(monkeypatch,lambda attempt,payload:
                                     vectors_for(payload) if attempt==1 else Response(403))
    client=AIClient(api_key="fake-key")
    client.cache_dir=tmp_path
    client.batch_size=2
    with pytest.raises(AIClientError):
        await client.get_embeddings_batch(["one","two","three"])
    assert len(list(tmp_path.glob("*.json")))==2
    assert len(calls)==2


@pytest.mark.asyncio
async def test_wrong_embedding_dimension_never_enters_cache(monkeypatch,tmp_path):
    install_embedding_provider(monkeypatch,lambda _,payload:Response(200,{"embeddings":[{"values":[1.]}],"embedding":{"values":[1.]}}))
    client=AIClient(api_key="fake-key")
    client.cache_dir=tmp_path
    with pytest.raises(AIClientError):
        await client.get_embeddings_batch(["bad dimension"])
    assert not list(tmp_path.glob("*.json"))


@pytest.mark.asyncio
async def test_indexing_checkpoints_batches_and_retry_preserves_chunk_ids(clean_tables,create_test_teacher,db_session,tmp_path):
    content="\n\n".join((f"Mục kiến thức {index}. "+"Tiến trình và bộ nhớ được hệ điều hành quản lý an toàn. "*18)
                         for index in range(30))
    file=tmp_path/"lesson.txt"
    file.write_text(content,encoding="utf-8")
    document=Document(id=uuid.uuid4(),owner_id=create_test_teacher.id,title="Large lesson QA",file_type="txt",
                      file_path=str(file),file_size_bytes=file.stat().st_size,
                      content_sha256=str(uuid.uuid4()),status="PROCESSING")
    db_session.add(document)
    await db_session.commit()

    class Chroma:
        def __init__(self):
            self.ids=set()
            self.delete_calls=0

        def delete_document_vectors(self,*_):
            self.delete_calls+=1
            self.ids.clear()

        def upsert_chunks(self,chunks,vectors,*_):
            assert len(chunks)==len(vectors)
            self.ids.update(chunk.vector_id for chunk in chunks)

        def get_existing_vector_ids(self,*_):
            return self.ids.copy()

    class Embeddings:
        def __init__(self,fail):
            self.calls=0
            self.fail=fail

        async def get_embeddings_batch(self,texts):
            self.calls+=1
            if self.fail and (self.calls==2 or len(texts)>8):
                raise AIClientError("Simulated provider failure")
            return [[1.]+[0.]*767 for _ in texts]

    chroma=Chroma()
    with pytest.raises(AIClientError):
        await run_ingestion_pipeline(document.id,document.owner_id,db=db_session,
                                     custom_ai_client=Embeddings(True),custom_chroma_service=chroma)
    chunks=(await db_session.execute(select(DocumentChunk).where(DocumentChunk.document_id==document.id))).scalars().all()
    assert len(chunks)>8 and len(chroma.ids)==8
    identities={chunk.id for chunk in chunks}
    await db_session.refresh(document)
    assert document.status=="ERROR" and document.page_count==1
    ready=await run_ingestion_pipeline(document.id,document.owner_id,db=db_session,
                                       custom_ai_client=Embeddings(False),custom_chroma_service=chroma)
    assert ready.status=="READY"
    after=(await db_session.execute(select(DocumentChunk).where(DocumentChunk.document_id==document.id))).scalars().all()
    assert {chunk.id for chunk in after}==identities
    assert len(chroma.ids)==len(after) and chroma.delete_calls==0


def chunk(content,index=0,start=0):
    return DocumentChunk(id=uuid.uuid4(),document_id=uuid.uuid4(),chunk_index=index,content=content,
                         token_count=max(1,len(content)//3),char_start=start,char_end=start+len(content),
                         content_sha256=str(uuid.uuid4()),vector_id=str(uuid.uuid4()),
                         embedding_model="test",embedding_dimension=768)


def test_catalog_excludes_existing_review_questions_but_preserves_exact_narrative_sources():
    content=("CHƯƠNG 1. TIẾN TRÌNH\nTiến trình là chương trình đang thực thi.\n"
             "1.7. Câu hỏi ôn tập\nCâu hỏi có sẵn: chọn đáp án đúng về tiến trình.\n"
             "CHƯƠNG 2. BỘ NHỚ\nBộ nhớ lưu dữ liệu của chương trình đang chạy.")
    source=chunk(content)
    catalog=LLMGenerator(use_mock=True)._build_evidence_catalog([source])
    quotes=[item["evidence_quote"] for item in catalog.values()]
    assert not any("Câu hỏi có sẵn" in quote for quote in quotes)
    assert any("Tiến trình là" in quote for quote in quotes)
    assert any("Bộ nhớ lưu" in quote for quote in quotes)
    assert all(source.content[item["evidence_start"]:item["evidence_end"]]==item["evidence_quote"] for item in catalog.values())


def test_topic_planner_includes_end_of_long_document():
    chunks=[chunk(f"Chủ đề phần {index}",index=index,start=index*100) for index in range(40)]
    chunks[-1].content="Tắt nghẽn và phòng tránh ở cuối giáo trình"
    document=Document(title="Hệ điều hành")
    queries=TopicPlanner().plan_topics(document,chunks,max_queries=4)
    assert any("Tắt nghẽn" in query for query in queries)


def test_context_budget_preserves_chapter_coverage():
    candidates=[RetrievedCandidate(uuid.uuid4(),index,"A"*350,1-index/100,
                                    {"chapter_id":chapter})
                for index,chapter in enumerate([1,1,1,2,3])]
    manager=TokenBudgetManager(max_total_tokens=1000,system_prompt_tokens=100,schema_instructions_tokens=100,
                               reserved_completion_tokens=400,safety_headroom_tokens=100)
    selected,tokens=manager.select_context_chunks(candidates)
    assert {candidate.metadata["chapter_id"] for candidate in selected}=={1,2,3}
    assert tokens<=300


def test_review_exclusion_survives_chunk_boundaries():
    first="CHƯƠNG 1. TIẾN TRÌNH\nTiến trình là chương trình đang chạy.\n1.7. Câu hỏi ôn tập\n"
    second="Câu hỏi có sẵn nằm ở chunk tiếp theo.\nCHƯƠNG 2. BỘ NHỚ\nBộ nhớ lưu dữ liệu."
    chunks=[chunk(first),chunk(second,index=1,start=len(first))]
    # These are consecutive chunks of ONE upload, not two different documents.
    chunks[1].document_id = chunks[0].document_id
    policy=analyze_sources(chunks)
    for item in chunks:
        item.generation_allowed_ranges=policy[item.id]["generation_allowed_ranges"]
    catalog=LLMGenerator(use_mock=True)._build_evidence_catalog(chunks)
    assert not any("Câu hỏi có sẵn" in source["evidence_quote"] for source in catalog.values())
    assert any("Bộ nhớ lưu" in source["evidence_quote"] for source in catalog.values())


def test_verifier_rejects_exact_but_excluded_source():
    item=chunk("Câu hỏi có sẵn không được làm nguồn.")
    item.generation_allowed_ranges=[]
    question=SimpleNamespace(sources=[SimpleNamespace(chunk_id=item.id,evidence_start=0,
                                                       evidence_end=len(item.content),evidence_quote=item.content)])
    valid,_=EvidenceVerifier().verify_evidence_quote(question,{item.id:item})
    assert not valid


def test_single_chunk_cannot_bypass_context_budget():
    manager=TokenBudgetManager(max_total_tokens=1000,system_prompt_tokens=100,schema_instructions_tokens=100,
                               reserved_completion_tokens=400,safety_headroom_tokens=100)
    selected,tokens=manager.select_context_chunks([RetrievedCandidate(uuid.uuid4(),0,"A"*2000,.9,{})])
    assert selected==[] and tokens==0


def test_pdf_preserves_vietnamese_and_escapes_title_without_leaking_answers():
    import pdfplumber
    from app.services.exporter import ExporterService
    question=SimpleNamespace(question_type="ESSAY",stem="Hệ điều hành quản lý bộ nhớ và tiến trình như thế nào?",
                             answers=[SimpleNamespace(answer_text="SECRET_ANSWER_NEVER_EXPORT")])
    exam=SimpleNamespace(title="Đề thi <Hệ điều hành> & Bộ nhớ",questions=[question])
    output=ExporterService().export_pdf(exam)
    with pdfplumber.open(output) as pdf:
        text="\n".join(page.extract_text() or "" for page in pdf.pages)
    assert exam.title in text
    assert question.stem in text
    assert "SECRET_ANSWER_NEVER_EXPORT" not in text
