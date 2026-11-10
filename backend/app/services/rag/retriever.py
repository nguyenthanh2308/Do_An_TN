import uuid
import logging
from typing import List, Dict, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.services.chroma import chroma_service, ChromaService, RetrievedCandidate
from app.services.ai_client import ai_client, AIClient
from app.services.rag.planner import topic_planner, TopicPlanner
from app.services.rag.source_policy import analyze_sources

logger = logging.getLogger(__name__)


class RAGError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class IndexInconsistentError(RAGError):
    def __init__(self, message: str = "Chỉ mục vector của tài liệu không đồng bộ với cơ sở dữ liệu. Vui lòng thực hiện lập chỉ mục lại (retry-index)."):
        super().__init__("INDEX_INCONSISTENT", message)


class ContextNotFoundError(RAGError):
    def __init__(self, message: str = "Chưa tìm được ngữ cảnh phù hợp cho yêu cầu tạo câu hỏi này; vui lòng kiểm tra chủ đề hoặc thử lại."):
        super().__init__("CONTEXT_NOT_FOUND", message)


class BroadRetriever:
    def __init__(
        self,
        chroma_svc: Optional[ChromaService] = None,
        client_ai: Optional[AIClient] = None,
        planner: Optional[TopicPlanner] = None,
    ):
        self.chroma_svc = chroma_svc or chroma_service
        self.client_ai = client_ai or ai_client
        self.planner = planner or topic_planner

    async def retrieve_broad_context(
        self, document_id: uuid.UUID, owner_id: uuid.UUID, db: AsyncSession,
        candidate_k: Optional[int] = None,
    ) -> List[RetrievedCandidate]:
        """Keep the legacy one-document entry point and score ordering."""
        return await self.retrieve_broad_context_many([document_id], owner_id, db, candidate_k)

    async def retrieve_broad_context_many(
        self, document_ids: List[uuid.UUID], owner_id: uuid.UUID, db: AsyncSession,
        candidate_k: Optional[int] = None,
    ) -> List[RetrievedCandidate]:
        """Retrieve each exact selected document before fair global token selection."""
        ids = list(dict.fromkeys(document_ids))
        if not ids:
            raise ContextNotFoundError("Cần chọn ít nhất một học liệu để truy xuất.")
        k = candidate_k if candidate_k is not None else settings.RETRIEVAL_CANDIDATE_K
        if k <= 0:
            raise ValueError("candidate_k phải là số nguyên dương.")

        # Validate the complete selected set before embeddings or vector queries.
        result = await db.execute(select(Document).where(
            Document.id.in_(ids), Document.owner_id == owner_id,
            Document.deleted_at.is_(None), Document.status == "READY",
        ))
        documents = {document.id: document for document in result.scalars().all()
                     if document.id in ids and document.owner_id == owner_id
                     and document.deleted_at is None and document.status == "READY"}
        if set(documents) != set(ids):
            raise ContextNotFoundError("Một hoặc nhiều học liệu đã chọn không khả dụng hoặc chưa sẵn sàng.")
        result = await db.execute(select(DocumentChunk).where(
            DocumentChunk.document_id.in_(ids),
        ).order_by(DocumentChunk.document_id, DocumentChunk.chunk_index))
        by_document = {document_id: [] for document_id in ids}
        for chunk in result.scalars().all():
            if chunk.document_id not in by_document:
                raise IndexInconsistentError()
            by_document[chunk.document_id].append(chunk)

        policies = {}
        for document_id, chunks in by_document.items():
            if not chunks:
                raise ContextNotFoundError("Một học liệu đã chọn chưa có phân đoạn để truy xuất.")
            expected = {chunk.vector_id for chunk in chunks}
            if expected != self.chroma_svc.get_existing_vector_ids(owner_id, document_id):
                raise IndexInconsistentError()
            policy = analyze_sources(chunks)
            if not any(item["generation_allowed_ranges"] for item in policy.values()):
                raise ContextNotFoundError("Một học liệu đã chọn chỉ có mục lục hoặc câu hỏi/bài tập có sẵn; không dùng làm nguồn sinh đề.")
            policies[document_id] = policy

        groups = []
        for document_id, chunks in by_document.items():
            policy = policies[document_id]
            eligible = {chunk.id: chunk for chunk in chunks
                        if policy[chunk.id]["generation_allowed_ranges"]}
            merged = {}
            for query in self.planner.plan_topics(documents[document_id], chunks):
                chapter_chunks = [chunk for chunk in eligible.values()
                                  if policy[chunk.id]["chapter_title"] == query]
                search_chunks = chapter_chunks or list(eligible.values())
                vector = await self.client_ai.get_embedding(query)
                candidates = self.chroma_svc.query_candidates(
                    query_embedding=vector, owner_id=owner_id, document_id=document_id,
                    n_results=k, eligible_chunk_ids=[str(chunk.id) for chunk in search_chunks],
                )
                allowed_ids = {chunk.id for chunk in search_chunks}
                for candidate in candidates:
                    # The immutable DB chunk is authoritative, including source identity.
                    if candidate.chunk_id not in allowed_ids:
                        continue
                    chunk = eligible[candidate.chunk_id]
                    metadata = {**candidate.metadata, **policy[chunk.id],
                                "document_id": str(document_id), "owner_id": str(owner_id)}
                    if len(ids) > 1:
                        metadata["chapter_id"] = f"{document_id}:{policy[chunk.id]['local_chapter_id']}"
                    trusted = RetrievedCandidate(chunk.id, chunk.chunk_index, chunk.content,
                                                 candidate.cosine_similarity, metadata)
                    if chunk.id not in merged or trusted.cosine_similarity > merged[chunk.id].cosine_similarity:
                        merged[chunk.id] = trusted
            if not merged:
                raise ContextNotFoundError("Chưa tìm được ngữ cảnh phù hợp cho một học liệu đã chọn; không suy ra học liệu thiếu kiến thức.")
            groups.append(sorted(merged.values(), key=lambda candidate: candidate.cosine_similarity, reverse=True))
        # candidate_k is per query/document; never truncate the combined pool to k.
        return [group[index] for index in range(max(map(len, groups)))
                for group in groups if index < len(group)]


broad_retriever = BroadRetriever()
