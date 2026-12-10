import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import pytest

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.job import GenerationJob
from app.models.question import Question
from app.schemas.question import BatchGenerationOutput, GeneratedQuestion
from app.services import job_runner as runner
from app.services.chroma import RetrievedCandidate
from app.services.llm_generator import GenerationError
from app.services.verifier import EvidenceVerifier


STEMS = [
    "Khóa chính định danh duy nhất từng hàng trong một bảng quan hệ.",
    "Bản sao lưu hỗ trợ khôi phục dữ liệu khi thiết bị lưu trữ bị hỏng.",
    "Chỉ mục hỗ trợ truy vấn nhanh các bản ghi có giá trị cần tìm.",
]


@pytest.fixture
def generation_job(monkeypatch):
    document = Document(id=uuid.uuid4())
    owner_id = uuid.uuid4()
    job = GenerationJob(
        id=uuid.uuid4(), owner_id=owner_id, document_id=document.id,
        status="QUEUED", created_at=datetime.now(timezone.utc), requested_count=3, valid_count=0,
        request_config={"question_count": 3, "ability_distribution": {"trung_binh": 100}, "question_types": ["TRUE_FALSE"]},
    )
    chunks = [
        DocumentChunk(id=uuid.uuid4(), document_id=document.id, chunk_index=index,
                      char_start=0, content=stem)
        for index, stem in enumerate(STEMS)
    ]
    rows = defaultdict(list, {GenerationJob: [job], Document: [document], DocumentChunk: chunks})

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def execute(self, statement):
            model = statement.column_descriptions[0]["entity"]
            selected = rows[model]
            if model == Question:
                selected = sorted(selected, key=lambda question: question.order_index)
            return SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: selected),
                scalar_one_or_none=lambda: selected[0] if selected else None,
            )

        async def get(self, model, identifier):
            return next(row for row in rows[model] if row.id == identifier)

        def add(self, row):
            rows[type(row)].append(row)

        def add_all(self, new_rows):
            for row in new_rows:
                self.add(row)

        async def flush(self):
            pass

        async def commit(self):
            pass

    async def retrieve(**_):
        return [RetrievedCandidate(chunk.id, chunk.chunk_index, chunk.content, 0.9,
                                   {"generation_allowed_ranges": [(0, len(chunk.content))]})
                for chunk in chunks]

    monkeypatch.setattr(runner, "get_session_factory", lambda: Session)
    monkeypatch.setattr(runner.broad_retriever, "retrieve_broad_context", retrieve)
    monkeypatch.setattr(runner.settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    monkeypatch.setattr(runner.settings, "APIVN_API_KEY", "fake-apivn-key")
    monkeypatch.setattr(runner.settings, "APIVN_BATCH_SIZE", 1)
    monkeypatch.setattr(runner.settings, "APIVN_GENERATION_CONCURRENCY", 2)
    monkeypatch.setattr(runner, "llm_generator", runner.LLMGenerator())
    return job, chunks, rows


class DistinctEmbeddings:
    async def get_embeddings_batch(self, texts):
        return [[float(text == stem) for stem in STEMS] for text in texts]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario,started_slots,saved_slots,status",
    [
        ("success", [1, 2, 3], [1, 2, 3], "SUCCEEDED"),
        ("duplicate", [1, 2, 3, 2], [1, 3, 2], "SUCCEEDED"),
        ("stop", [1, 2], [2], "PARTIAL_FAILED"),
        ("cancel", [1, 2], [], "CANCELLED"),
    ],
)
async def test_apivn_sub_batches_merge_in_slot_order(
    monkeypatch, generation_job, scenario, started_slots, saved_slots, status,
):
    job, chunks, rows = generation_job
    second_finished = asyncio.Event()
    calls = []
    completed = []

    async def generate(self, slots, existing_stems, **_):
        (slot,) = slots
        index = slot["slot_index"]
        calls.append((index, self, existing_stems))
        self.last_provider_call_count = 1
        self.last_provider_events = [{"provider": "apivn", "request_latency_ms": 1.0}]
        if index == 1:
            await asyncio.wait_for(second_finished.wait(), timeout=2)
            assert len(calls) == 2
            if scenario == "stop":
                raise GenerationError("SEMANTIC_REVIEW_PROVIDER_ERROR", "Test stop")
        if index == 2 and not existing_stems:
            if scenario == "cancel":
                job.cancel_requested_at = datetime.now(timezone.utc)
            second_finished.set()
        chunk = chunks[index - 1]
        stem = STEMS[0] if scenario == "duplicate" and index == 2 and not existing_stems else chunk.content
        completed.append(index)
        self.last_question_provenance = [{"slot_index": index, "provider": "apivn", "model": "test"}]
        return BatchGenerationOutput(questions=[GeneratedQuestion(
            slot_index=index, question_type="TRUE_FALSE", ability_level="trung_binh", bloom_level="Remember",
            stem=stem, answer_text="TRUE", explanation="Mệnh đề trùng khớp với dẫn chứng.",
            sources=[{"chunk_id": chunk.id, "evidence_start": 0, "evidence_end": len(chunk.content),
                      "evidence_quote": chunk.content}],
        )])

    monkeypatch.setattr(runner.LLMGenerator, "generate_questions", generate)
    verifier = EvidenceVerifier(client_ai=DistinctEmbeddings())
    await runner._execute_generation_job(job.id, job.owner_id, custom_verifier=verifier)

    assert [index for index, _, _ in calls] == started_slots
    assert calls[0][1] is not calls[1][1]
    assert calls[0][2] == calls[1][2] == []
    assert completed[0] == 2
    assert [question.stem for question in rows[Question]] == [STEMS[index - 1] for index in saved_slots]
    assert sorted(question.order_index for question in rows[Question]) == list(range(1, len(saved_slots) + 1))
    assert job.status == status
    assert job.valid_count == len(saved_slots)
    assert job.attempt_count == len(started_slots)
    assert len(job.checkpoint_json["provider_events"]) == len(started_slots)
    assert job.checkpoint_json.get("accepted_slot_indices", []) == sorted(saved_slots)
    if scenario == "stop":
        assert job.error_code == "SEMANTIC_REVIEW_PROVIDER_ERROR"
    if scenario == "duplicate":
        assert job.checkpoint_json["rejection_by_slot"]["2"]["DUPLICATE_QUESTION"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("distribution,expected", [
    ({"trung_binh": 67, "kha": 33}, [[(1, "trung_binh"), (2, "trung_binh")], [(3, "kha")]]),
    ({"kha": 100}, [[(1, "kha"), (2, "kha")], [(3, "kha")]]),
    ({"gioi": 100}, [[(1, "gioi")], [(2, "gioi")]]),
])
async def test_apivn_groups_contiguous_abilities_before_building_waves(monkeypatch, generation_job, distribution, expected):
    job, _, _ = generation_job
    job.request_config = {**job.request_config, "ability_distribution": distribution}
    monkeypatch.setattr(runner.settings, "APIVN_BATCH_SIZE", 4)
    groups = []

    async def generate(self, slots, **_):
        groups.append([(slot["slot_index"], slot["ability_level"]) for slot in slots])
        raise GenerationError("PROVIDER_UNAVAILABLE", "Controlled stop")

    monkeypatch.setattr(runner.LLMGenerator, "generate_questions", generate)
    await runner._execute_generation_job(job.id, job.owner_id)

    assert groups == expected
    assert job.status == "FAILED"
    assert job.checkpoint_json["completed_batches"] == 2
