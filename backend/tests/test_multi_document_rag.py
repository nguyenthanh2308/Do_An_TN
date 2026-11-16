"""Selected-document isolation and fair whole-source budgeting, without provider calls."""
import uuid
from types import SimpleNamespace

import pytest

from app.services.chroma import RetrievedCandidate
from app.services.llm_generator import LLMGenerator
from app.services.rag.budget import TokenBudgetError, TokenBudgetManager
from app.services.rag.retriever import BroadRetriever, ContextNotFoundError, IndexInconsistentError
from app.services.rag.source_policy import analyze_sources


def _chunk(document_id, content, index=0, start=0):
    return SimpleNamespace(id=uuid.uuid4(), document_id=document_id, content=content, chunk_index=index,
                           char_start=start, vector_id=str(uuid.uuid4()))


def _generator():
    generator = LLMGenerator.__new__(LLMGenerator)
    generator._catalog_cache = None
    generator.last_diagnostics = []
    return generator


def _budget(limit):
    return TokenBudgetManager(max_total_tokens=limit, system_prompt_tokens=0, schema_instructions_tokens=0,
                              reserved_completion_tokens=0, safety_headroom_tokens=0)


def _candidate(document_id, cost, score, chapter="1"):
    return RetrievedCandidate(uuid.uuid4(), 0, str(cost), score,
                              {"document_id": str(document_id), "chapter_id": chapter})


def test_review_only_document_cannot_be_revived_by_another_document_at_same_offsets():
    a = _chunk(uuid.uuid4(), "CÂU HỎI ÔN TẬP\nCâu hỏi có sẵn không được dùng làm nguồn.")
    b = _chunk(uuid.uuid4(), "Khóa ngoại tham chiếu đến hàng tồn tại; thao tác ghi sai liên kết phải bị từ chối.")
    assert analyze_sources([a])[a.id]["generation_allowed_ranges"] == []
    policy = analyze_sources([a, b])
    assert policy[a.id]["generation_allowed_ranges"] == []
    assert policy[b.id]["generation_allowed_ranges"]
    catalog = _generator()._build_evidence_catalog([a, b])
    assert catalog and all(source["chunk_id"] == b.id for source in catalog.values())


def test_review_exclusion_crosses_chunks_only_within_its_own_document():
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    a1 = _chunk(doc_a, "CHƯƠNG 1. GIAO DỊCH\n\nGiao dịch phải lưu toàn bộ thay đổi liên quan cùng một lần.\n\nCÂU HỎI ÔN TẬP\n")
    a2 = _chunk(doc_a, "Câu hỏi có sẵn ở đoạn tiếp theo không được dùng làm nguồn.", 1, len(a1.content))
    b = _chunk(doc_b, "CHƯƠNG 1. KHÓA NGOẠI\n\nKhóa ngoại tham chiếu đến hàng tồn tại và ngăn thao tác ghi sai liên kết.")
    policy = analyze_sources([a1, b, a2])
    assert policy[a2.id]["generation_allowed_ranges"] == []
    assert policy[b.id]["generation_allowed_ranges"]
    assert policy[a1.id]["chapter_id"] != policy[b.id]["chapter_id"]
    catalog = _generator()._build_evidence_catalog([a1, b, a2])
    assert not any(source["chunk_id"] == a2.id for source in catalog.values())
    assert {source["chunk_id"] for source in catalog.values()} >= {a1.id, b.id}
    for source in catalog.values():
        chunk = next(item for item in [a1, b, a2] if item.id == source["chunk_id"])
        assert chunk.content[source["evidence_start"]:source["evidence_end"]] == source["evidence_quote"]
        assert source["document_id"] == chunk.document_id


def test_catalog_cache_tracks_document_identity_and_preserves_unique_aliases():
    a = _chunk(uuid.uuid4(), "Giao dịch phải lưu toàn bộ thay đổi liên quan để bảo đảm tính toàn vẹn dữ liệu.")
    b = _chunk(uuid.uuid4(), "Khóa ngoại tham chiếu đến hàng đã tồn tại và ngăn thao tác ghi sai liên kết.")
    generator = _generator()
    first = generator._build_evidence_catalog([a, b])
    assert len(first) == len(set(first)) == 2
    original = a.document_id
    a.document_id = uuid.uuid4()
    second = generator._build_evidence_catalog([a, b])
    assert {source["document_id"] for source in second.values()} == {a.document_id, b.document_id}
    assert original not in {source["document_id"] for source in second.values()}


def test_global_budget_reserves_document_coverage_before_a_large_top_scoring_chunk(monkeypatch):
    monkeypatch.setattr("app.services.rag.budget.estimate_token_count", lambda text: int(text))
    a, b = uuid.uuid4(), uuid.uuid4()
    expensive = _candidate(a, 80, .99)
    compact = _candidate(a, 20, .9)
    short = _candidate(b, 40, .1)
    selected, tokens = _budget(100).select_context_chunks([expensive, compact, short])
    assert {candidate.metadata["document_id"] for candidate in selected} == {str(a), str(b)}
    assert tokens <= 100 and short in selected


def test_fair_budget_redistributes_unused_short_document_share_without_chunk_count_cap(monkeypatch):
    monkeypatch.setattr("app.services.rag.budget.estimate_token_count", lambda text: int(text))
    a, b = uuid.uuid4(), uuid.uuid4()
    candidates = [_candidate(a, 10, .99 - index / 100) for index in range(12)] + [_candidate(b, 5, .1)]
    selected, tokens = _budget(125).select_context_chunks(candidates)
    assert len(selected) == 13 and tokens == 125


def test_global_budget_does_not_silently_drop_a_selected_document_when_minimum_cannot_fit(monkeypatch):
    monkeypatch.setattr("app.services.rag.budget.estimate_token_count", lambda text: int(text))
    candidates = [_candidate(uuid.uuid4(), 60, .9), _candidate(uuid.uuid4(), 60, .8)]
    with pytest.raises(TokenBudgetError) as error:
        _budget(100).select_context_chunks(candidates)
    assert error.value.code == "MULTI_DOCUMENT_BUDGET_TOO_SMALL"


def test_planner_uses_both_documents_then_prefers_fresh_fact_paragraphs():
    a, b = uuid.uuid4(), uuid.uuid4()
    chunks = [_chunk(a, f"Nếu giao dịch {index} thất bại, rollback phải ngăn dữ liệu bị lưu một phần.", index, index * 100)
              for index in range(8)]
    chunks.append(_chunk(b, "Khóa ngoại tham chiếu đến hàng đã tồn tại và ngăn thao tác ghi sai liên kết."))
    generator = _generator()
    slots = [{"slot_index": index + 1, "question_type": "MCQ", "ability_level": "trung_binh",
              "allowed_bloom_levels": ["Remember", "Understand"]} for index in range(4)]
    catalog = generator._build_evidence_catalog(chunks)
    planned = generator.plan_source_focus(slots, chunks)
    chosen = [catalog[slot["preferred_evidence_ids"][0]]["document_id"] for slot in planned]
    # Repeating the single fact in b merely to make the document counts equal
    # would produce near-duplicate questions. Both documents still contribute.
    assert chosen.count(a) == 3 and chosen.count(b) == 1
    for slot in planned:
        primary = catalog[slot["preferred_evidence_ids"][0]]
        assert all(catalog[key]["chunk_id"] == primary["chunk_id"] for key in slot["supporting_evidence_ids"])


class _Result:
    def __init__(self, rows):
        self.rows = rows
    def scalars(self):
        return self
    def all(self):
        return self.rows


class _DB:
    def __init__(self, documents, chunks):
        self.documents, self.chunks, self.statements = documents, chunks, []
    async def execute(self, statement):
        self.statements.append(statement)
        entity = statement.column_descriptions[0]["entity"]
        return _Result(self.documents if entity.__name__ == "Document" else self.chunks)


class _Embeddings:
    def __init__(self):
        self.queries = []
    async def get_embedding(self, query):
        self.queries.append(query)
        return [1.0]


class _Planner:
    def plan_topics(self, document, chunks):
        return [document.title]


class _Chroma:
    def __init__(self, chunks):
        self.chunks, self.requests = chunks, []
        self.missing_document = None
        self.injected = None
    def count_vectors(self, owner_id, document_id):
        return len(self.get_existing_vector_ids(owner_id, document_id))
    def get_existing_vector_ids(self, owner_id, document_id):
        ids = {chunk.vector_id for chunk in self.chunks if chunk.document_id == document_id}
        return set() if document_id == self.missing_document else ids
    def query_candidates(self, **kwargs):
        self.requests.append(kwargs)
        values = [RetrievedCandidate(chunk.id, chunk.chunk_index, "untrusted vector-store text", .9,
                                     {"document_id": "spoofed", "owner_id": "spoofed"})
                  for chunk in self.chunks if chunk.document_id == kwargs["document_id"]
                  and str(chunk.id) in kwargs["eligible_chunk_ids"]]
        return values + ([self.injected] if self.injected else [])


def _retrieval_fixture():
    owner, a, b = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    docs = [SimpleNamespace(id=doc_id, owner_id=owner, deleted_at=None, status="READY", title=f"Document {index}")
            for index, doc_id in enumerate([a, b])]
    chunks = [_chunk(doc_id, f"Khóa ngoại {index} tham chiếu đến hàng tồn tại và ngăn thao tác ghi sai liên kết.")
              for index, doc_id in enumerate([a, b])]
    chroma, embeddings = _Chroma(chunks), _Embeddings()
    retriever = BroadRetriever(chroma_svc=chroma, client_ai=embeddings, planner=_Planner())
    return owner, docs, chunks, chroma, embeddings, retriever


@pytest.mark.asyncio
async def test_many_retrieval_scopes_each_search_and_replaces_untrusted_source_metadata():
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    outsider = _chunk(uuid.uuid4(), "Unselected content must not be used.")
    chroma.injected = RetrievedCandidate(outsider.id, 0, outsider.content, 1.0, {"document_id": str(outsider.document_id)})
    values = await retriever.retrieve_broad_context_many([doc.id for doc in docs], owner, _DB(docs, chunks), candidate_k=3)
    assert {value.chunk_id for value in values} == {chunk.id for chunk in chunks}
    assert len(chroma.requests) == 2
    for request in chroma.requests:
        assert request["owner_id"] == owner
        assert request["document_id"] in {doc.id for doc in docs}
        assert request["n_results"] == 3
    for value in values:
        chunk = next(chunk for chunk in chunks if chunk.id == value.chunk_id)
        assert value.content == chunk.content
        assert value.metadata["document_id"] == str(chunk.document_id)
        assert value.metadata["owner_id"] == str(owner)


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_kind", ["foreign_owner", "deleted", "not_ready", "missing"])
async def test_all_selected_documents_are_validated_before_any_embedding_call(bad_kind):
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    requested = [doc.id for doc in docs]
    if bad_kind == "foreign_owner": docs[1].owner_id = uuid.uuid4()
    elif bad_kind == "deleted": docs[1].deleted_at = "2026-11-05"
    elif bad_kind == "not_ready": docs[1].status = "PROCESSING"
    else: docs.pop()
    with pytest.raises(ContextNotFoundError):
        await retriever.retrieve_broad_context_many(requested, owner, _DB(docs, chunks))
    assert embeddings.queries == [] and chroma.requests == []


@pytest.mark.asyncio
async def test_any_selected_document_with_inconsistent_index_fails_before_embedding():
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    chroma.missing_document = docs[1].id
    with pytest.raises(IndexInconsistentError):
        await retriever.retrieve_broad_context_many([doc.id for doc in docs], owner, _DB(docs, chunks))
    assert embeddings.queries == []


@pytest.mark.asyncio
async def test_one_chunk_document_is_valid_and_duplicate_selected_ids_are_deduplicated():
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    requested = [docs[0].id, docs[1].id, docs[1].id]
    values = await retriever.retrieve_broad_context_many(requested, owner, _DB(docs, chunks))
    assert len(values) == 2 and len(chroma.requests) == 2


def test_many_chapters_in_one_document_cannot_take_the_other_documents_first_budget_turn(monkeypatch):
    monkeypatch.setattr("app.services.rag.budget.estimate_token_count", lambda text: int(text))
    a, b = uuid.uuid4(), uuid.uuid4()
    candidates = [_candidate(a, 10, .99 - index / 100, chapter=str(index)) for index in range(10)]
    candidates.append(_candidate(b, 10, .01))
    selected, tokens = _budget(20).select_context_chunks(candidates)
    assert tokens == 20 and len(selected) == 2
    assert {candidate.metadata["document_id"] for candidate in selected} == {str(a), str(b)}


def test_high_bloom_uses_rich_rules_before_forcing_a_definition_only_document():
    a = _chunk(uuid.uuid4(), "Khóa chính định danh duy nhất một hàng trong một bảng dữ liệu quan hệ.")
    b = _chunk(uuid.uuid4(), "Nếu một thay đổi trong giao dịch thất bại, rollback phải ngăn dữ liệu bị lưu một phần. "
               "Không giữ giao dịch mở khi chờ dịch vụ qua mạng vì điều đó kéo dài thời gian giữ tài nguyên.")
    generator = _generator()
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate", "Create"]}
    catalog = generator._build_evidence_catalog([a, b])
    focused = generator.plan_source_focus([slot], [a, b])[0]
    assert catalog[focused["preferred_evidence_ids"][0]]["document_id"] == b.document_id


@pytest.mark.asyncio
async def test_single_document_entry_point_still_accepts_a_one_chunk_document():
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    values = await retriever.retrieve_broad_context(docs[0].id, owner, _DB(docs[:1], chunks[:1]))
    assert len(values) == 1 and values[0].chunk_id == chunks[0].id


@pytest.mark.asyncio
async def test_a_selected_review_only_document_fails_the_selection_before_embedding():
    owner, docs, chunks, chroma, embeddings, retriever = _retrieval_fixture()
    chunks[1].content = "CÂU HỎI ÔN TẬP\nCâu hỏi có sẵn không được dùng làm căn cứ sinh mới."
    with pytest.raises(ContextNotFoundError):
        await retriever.retrieve_broad_context_many([doc.id for doc in docs], owner, _DB(docs, chunks))
    assert embeddings.queries == []
