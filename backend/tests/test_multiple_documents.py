"""Multi-source API and persistence checks; external AI/vector calls are mocked."""
import importlib
import importlib.util
from pathlib import Path
import uuid

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core.security import create_access_token
from app.models.answer import Answer
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.document_association import ExamDocument, JobDocument
from app.models.exam import Exam
from app.models.job import GenerationJob
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.user import User
from app.schemas.job import CreateGenerationJobRequest, canonical_generation_config
from app.services.chroma import RetrievedCandidate
from app.services.job_runner import compute_request_hash
from app.services.llm_generator import LLMGenerator
from app.services.verifier import EvidenceVerifier

jobs_api = importlib.import_module("app.api.v1.endpoints.jobs")
documents_api = importlib.import_module("app.api.v1.endpoints.documents")
runner = importlib.import_module("app.services.job_runner")


def config(**changes):
    return {"question_count": 10, "ability_distribution": {"trung_binh": 100, "kha": 0, "gioi": 0},
            "question_types": ["TRUE_FALSE"], "exam_profile": "BALANCED", "language": "vi", **changes}


def document(owner_id, identity, title, status="READY"):
    return Document(id=identity, owner_id=owner_id, title=title, file_type="txt", file_path="synthetic",
                    file_size_bytes=200, content_sha256=str(uuid.uuid4()), status=status)


@pytest_asyncio.fixture
async def sources(clean_tables, create_test_teacher, db_session, monkeypatch):
    teacher = await db_session.get(User, create_test_teacher.id)
    teacher.must_change_password = False
    docs = [document(teacher.id, uuid.UUID(int=100), "Cơ sở dữ liệu"),
            document(teacher.id, uuid.UUID(int=200), "Sao lưu dữ liệu")]
    db_session.add_all(docs)
    await db_session.flush()
    chunks = []
    for doc, text in zip(docs, ["Khóa chính định danh duy nhất một hàng trong bảng dữ liệu quan hệ.",
                               "Sao lưu định kỳ giúp khôi phục dữ liệu quan trọng khi thiết bị lưu trữ bị hỏng."]):
        chunk = DocumentChunk(id=uuid.uuid4(), document_id=doc.id, chunk_index=0,
                              content=text, token_count=40, char_start=0, char_end=len(text),
                              content_sha256="multi", vector_id=str(uuid.uuid4()),
                              embedding_model="unit", embedding_dimension=768)
        chunks.append(chunk)
    db_session.add_all(chunks)
    await db_session.commit()
    token = create_access_token({"sub": str(teacher.id), "credential_version": teacher.credential_version})

    async def no_background(*_):
        pass

    monkeypatch.setattr(jobs_api, "execute_generation_job", no_background)
    return teacher.id, docs, chunks, {"Authorization": "Bearer " + token}


@pytest.mark.parametrize("fields", [{}, {"document_ids": []},
    {"document_id": str(uuid.UUID(int=1)), "document_ids": [str(uuid.UUID(int=1))]},
    {"document_ids": [str(uuid.UUID(int=1)), str(uuid.UUID(int=1))]},
    {"document_ids": [str(uuid.UUID(int=i)) for i in range(1, 22)]}])
def test_request_requires_one_nonempty_unique_bounded_source_form(fields):
    with pytest.raises(ValidationError):
        CreateGenerationJobRequest.model_validate(config(**fields))


def test_canonical_hash_ignores_source_order_and_legacy_single_form():
    first, second = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
    normalize = lambda value: compute_request_hash(canonical_generation_config(config(**value)))
    assert normalize({"document_ids": [first, second]}) == normalize({"document_ids": [second, first]})
    assert normalize({"document_id": first}) == normalize({"document_ids": [first]})


@pytest.mark.asyncio
@pytest.mark.parametrize("question_count", [10, 20])
async def test_create_multi_job_is_canonical_and_idempotent(client, db_session, sources, question_count):
    owner_id, docs, _chunks, headers = sources
    ids = [str(doc.id) for doc in docs]
    request_headers = {**headers, "Idempotency-Key": "multi-canonical-" + str(question_count)}
    body = config(document_ids=list(reversed(ids)), question_count=question_count)
    response = await client.post("/api/v1/generation-jobs", json=body, headers=request_headers)
    assert response.status_code == 202, response.text
    job_id = uuid.UUID(response.json()["job_id"])
    job = await db_session.get(GenerationJob, job_id)
    assert job.owner_id == owner_id and job.document_id == docs[0].id
    assert job.request_config["document_ids"] == ids
    assert job.request_config["document_id"] == ids[0]
    links = (await db_session.execute(select(JobDocument.document_id).where(JobDocument.job_id == job_id))).scalars().all()
    assert set(links) == {doc.id for doc in docs}
    repeated = await client.post("/api/v1/generation-jobs", json={**body, "document_ids": ids}, headers=request_headers)
    assert repeated.status_code == 202 and repeated.json()["job_id"] == str(job_id)
    status = await client.get(f"/api/v1/generation-jobs/{job_id}", headers=headers)
    assert status.json()["document_ids"] == ids
    conflict = await client.post("/api/v1/generation-jobs", json={**body, "question_count": 11}, headers=request_headers)
    assert conflict.status_code == 409 and conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"


@pytest.mark.asyncio
async def test_historical_single_job_hash_replays_with_both_supported_input_forms(client, db_session, sources):
    owner_id, docs, _chunks, headers = sources
    old_config = config(document_id=str(docs[0].id))
    old_hash = compute_request_hash(old_config)
    job = GenerationJob(owner_id=owner_id, document_id=docs[0].id, idempotency_key="legacy-replay",
                        requested_count=10, provider_model="unit", status="SUCCEEDED",
                        request_config=old_config, request_hash=old_hash)
    db_session.add(job)
    await db_session.commit()
    for fields in ({"document_id": str(docs[0].id)}, {"document_ids": [str(docs[0].id)]}):
        response = await client.post("/api/v1/generation-jobs", json=config(**fields),
                                     headers={**headers, "Idempotency-Key": "legacy-replay"})
        assert response.status_code == 200 and response.json()["job_id"] == str(job.id)
    await db_session.refresh(job)
    assert job.request_hash == old_hash and "document_ids" not in job.request_config


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_source", ["foreign", "not_ready", "deleted"])
async def test_all_sources_must_be_owned_ready_and_not_deleted(client, db_session, sources, invalid_source):
    owner_id, docs, _chunks, headers = sources
    bad = docs[1]
    if invalid_source == "foreign":
        other = User(email="multi-other@example.com", full_name="Other", password_hash="unused",
                     role="teacher", must_change_password=False, credential_version=1)
        db_session.add(other)
        await db_session.flush()
        bad.owner_id = other.id
    elif invalid_source == "not_ready":
        bad.status = "PROCESSING"
    else:
        from datetime import datetime, timezone
        bad.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    response = await client.post("/api/v1/generation-jobs", json=config(document_ids=[str(doc.id) for doc in docs]),
                                 headers={**headers, "Idempotency-Key": "multi-owner-validation"})
    assert response.status_code == (409 if invalid_source == "not_ready" else 404)
    assert (await db_session.execute(select(func.count(GenerationJob.id)))).scalar_one() == 0
    assert (await db_session.execute(select(func.count(JobDocument.job_id)))).scalar_one() == 0


@pytest.mark.asyncio
async def test_active_secondary_source_cannot_be_deleted_or_reindexed_but_history_can(client, db_session, sources, monkeypatch):
    _owner_id, docs, _chunks, headers = sources
    response = await client.post("/api/v1/generation-jobs", json=config(document_ids=[str(doc.id) for doc in docs]),
                                 headers={**headers, "Idempotency-Key": "active-source-guard"})
    job_id = uuid.UUID(response.json()["job_id"])
    purged = []
    monkeypatch.setattr(documents_api.chroma_service, "delete_document_vectors", lambda *args: purged.append(args))
    for method, suffix in (("delete", ""), ("post", "/retry-index")):
        blocked = await getattr(client, method)(f"/api/v1/documents/{docs[1].id}{suffix}", headers=headers)
        assert blocked.status_code == 409 and blocked.json()["code"] == "DOCUMENT_IN_USE"
    assert not purged
    job = await db_session.get(GenerationJob, job_id)
    job.status = "SUCCEEDED"
    await db_session.commit()
    deleted = await client.delete(f"/api/v1/documents/{docs[1].id}", headers=headers)
    assert deleted.status_code == 204 and len(purged) == 1
    await db_session.refresh(docs[1])
    assert docs[1].deleted_at is not None


@pytest.mark.asyncio
async def test_selected_secondary_document_has_real_restrict_foreign_key(db_session, sources):
    owner_id, docs, _chunks, _headers = sources
    job = GenerationJob(owner_id=owner_id, document_id=docs[0].id, idempotency_key="secondary-fk",
                        requested_count=10, provider_model="unit", request_config=config(document_id=str(docs[0].id)),
                        request_hash="f" * 64)
    db_session.add(job)
    await db_session.flush()
    db_session.add(JobDocument(job_id=job.id, document_id=docs[1].id))
    await db_session.commit()
    with pytest.raises(IntegrityError):
        await db_session.execute(delete(Document).where(Document.id == docs[1].id))
    await db_session.rollback()


async def create_exam(db, owner_id, docs, chunks, linked=True):
    exam = Exam(owner_id=owner_id, document_id=docs[0].id, title="Multi-source exam", total_questions=2,
                ability_distribution={"trung_binh": 100, "kha": 0, "gioi": 0})
    db.add(exam)
    await db.flush()
    if linked:
        db.add_all([ExamDocument(exam_id=exam.id, document_id=doc.id) for doc in docs])
    for position, chunk in enumerate(chunks, 1):
        question = Question(exam_id=exam.id, question_type="TRUE_FALSE", ability_level="trung_binh",
                            bloom_level="Remember", stem=chunk.content, order_index=position)
        db.add(question)
        await db.flush()
        db.add(Answer(question_id=question.id, answer_text="TRUE", is_correct=True, explanation="Grounded"))
        db.add(QuestionSource(question_id=question.id, chunk_id=chunk.id, evidence_start=0,
                              evidence_end=len(chunk.content), evidence_quote=chunk.content))
    await db.commit()
    return exam


@pytest.mark.asyncio
async def test_exam_provenance_and_copy_keep_every_source_document(client, db_session, sources, monkeypatch):
    owner_id, docs, chunks, headers = sources
    exam = await create_exam(db_session, owner_id, docs, chunks)
    for target_id in [exam.id]:
        response = await client.get(f"/api/v1/exams/{target_id}", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["document_ids"] == [str(doc.id) for doc in docs]
        assert data["selected_documents"] == [{"id": str(doc.id), "title": doc.title} for doc in docs]
        assert [q["sources"][0]["document_id"] for q in data["questions"]] == [str(doc.id) for doc in docs]
        assert [q["sources"][0]["document_title"] for q in data["questions"]] == [doc.title for doc in docs]
    copied = await client.post(f"/api/v1/exams/{exam.id}/copy", headers=headers)
    assert copied.status_code == 201, copied.text
    copied_id = copied.json()["id"]
    detail = (await client.get(f"/api/v1/exams/{copied_id}", headers=headers)).json()
    assert detail["document_ids"] == [str(doc.id) for doc in docs]
    assert [q["sources"][0]["evidence_quote"] for q in detail["questions"]] == [chunk.content for chunk in chunks]
    monkeypatch.setattr(documents_api.chroma_service, "delete_document_vectors", lambda *_: None)
    assert (await client.delete(f"/api/v1/documents/{docs[1].id}", headers=headers)).status_code == 204
    preserved = (await client.get(f"/api/v1/exams/{exam.id}", headers=headers)).json()
    assert preserved["questions"][1]["sources"][0]["document_title"] == docs[1].title
    assert (await client.delete(f"/api/v1/exams/{copied_id}", headers=headers)).status_code == 204
    assert (await db_session.execute(select(ExamDocument).where(ExamDocument.exam_id == uuid.UUID(copied_id)))).scalars().all() == []


@pytest.mark.asyncio
async def test_legacy_exam_without_associations_still_has_primary_source_detail(client, db_session, sources):
    owner_id, docs, chunks, headers = sources
    exam = await create_exam(db_session, owner_id, docs[:1], chunks[:1], linked=False)
    detail = (await client.get(f"/api/v1/exams/{exam.id}", headers=headers)).json()
    assert detail["document_id"] == str(docs[0].id)
    assert detail["document_ids"] == [str(docs[0].id)]


@pytest.mark.asyncio
@pytest.mark.parametrize("rogue_context", [False, True])
async def test_runner_retrieves_all_selected_docs_and_rejects_unselected_context(db_session, sources, monkeypatch, rogue_context):
    owner_id, docs, chunks, _headers = sources
    ids = [doc.id for doc in docs]
    rogue_id = None
    if rogue_context:
        unselected = document(owner_id, uuid.UUID(int=300), "Unselected source")
        db_session.add(unselected)
        await db_session.flush()
        text = "Xác thực người dùng bảo vệ dữ liệu nhạy cảm của hệ thống."
        rogue = DocumentChunk(id=uuid.uuid4(), document_id=unselected.id, chunk_index=0,
                              content=text, token_count=40, char_start=0, char_end=len(text),
                              content_sha256="rogue", vector_id=str(uuid.uuid4()),
                              embedding_model="unit", embedding_dimension=768)
        db_session.add(rogue)
        rogue_id = rogue.id
    request = canonical_generation_config(config(document_ids=[str(value) for value in ids], question_count=2))
    job = GenerationJob(owner_id=owner_id, document_id=ids[0], idempotency_key="runner-multiple",
                        requested_count=2, provider_model="unit", request_config=request,
                        request_hash=compute_request_hash(request))
    db_session.add(job)
    await db_session.flush()
    db_session.add_all([JobDocument(job_id=job.id, document_id=value) for value in ids])
    await db_session.commit()

    async def retrieve(**kwargs):
        assert kwargs["document_ids"] == ids and kwargs["owner_id"] == owner_id
        candidates = [RetrievedCandidate(chunk.id, 0, chunk.content, .9,
                                          {"document_id": str(chunk.document_id), "chapter_id": str(chunk.document_id)})
                      for chunk in chunks]
        if rogue_context:
            # The ID exists and belongs to this owner, but its document was not
            # selected. Candidate metadata cannot grant access to that source.
            candidates[1].chunk_id = rogue_id
        return candidates

    class NoDuplicates(EvidenceVerifier):
        async def check_duplicate_questions(self, new_questions, existing_stems, **_):
            return [False] * len(new_questions)

    monkeypatch.setattr(runner.broad_retriever, "retrieve_broad_context_many", retrieve)
    await runner.execute_generation_job(job.id, owner_id, LLMGenerator(use_mock=True), NoDuplicates())
    await db_session.refresh(job)
    if rogue_context:
        assert job.status == "FAILED" and job.error_code == "INDEX_INCONSISTENT"
        assert job.checkpoint_json["stage_timings_ms"]["retrieval"] >= 0
        assert job.checkpoint_json["stage_timings_ms"]["end_to_end"] >= 0
        assert (await db_session.execute(select(Exam).where(Exam.job_id == job.id))).scalar_one_or_none() is None
    else:
        assert job.status == "SUCCEEDED" and job.valid_count == 2
        exam = (await db_session.execute(select(Exam).where(Exam.job_id == job.id))).scalar_one()
        assert set((await db_session.execute(select(ExamDocument.document_id).where(ExamDocument.exam_id == exam.id))).scalars()) == set(ids)
        cited_docs = (await db_session.execute(select(DocumentChunk.document_id).join(QuestionSource)
                    .join(Question).where(Question.exam_id == exam.id))).scalars().all()
        assert set(cited_docs) == set(ids)


def test_migration_plan_adds_only_associations_and_backfills_legacy_primary(monkeypatch):
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0002_multiple_documents.py"
    spec = importlib.util.spec_from_file_location("multi_document_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    tables, statements = [], []
    monkeypatch.setattr(migration.op, "create_table", lambda name, *columns: tables.append((name, columns)))
    monkeypatch.setattr(migration.op, "create_index", lambda *_: None)
    monkeypatch.setattr(migration.op, "execute", lambda sql: statements.append(str(sql)))
    migration.upgrade()
    assert [name for name, _ in tables] == ["job_documents", "exam_documents"]
    assert statements == [
        "INSERT INTO job_documents (job_id, document_id) SELECT id, document_id FROM generation_jobs",
        "INSERT INTO exam_documents (exam_id, document_id) SELECT id, document_id FROM exams",
    ]
