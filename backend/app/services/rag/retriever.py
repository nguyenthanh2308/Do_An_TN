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
        self,
        document_id: uuid.UUID,
        owner_id: uuid.UUID,
        db: AsyncSession,
        candidate_k: Optional[int] = None,
    ) -> List[RetrievedCandidate]:
        k = candidate_k or settings.RETRIEVAL_CANDIDATE_K

        # 1. Fetch document and chunks from PostgreSQL (Source of Truth)
        doc_stmt = select(Document).where(
            Document.id == document_id,
            Document.owner_id == owner_id,
            Document.deleted_at.is_(None),
        )
        doc_res = await db.execute(doc_stmt)
        document = doc_res.scalar_one_or_none()

        if not document:
            raise ContextNotFoundError("Không tìm thấy tài liệu học liệu được yêu cầu.")

        chunks_stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        chunks_res = await db.execute(chunks_stmt)
        chunks = chunks_res.scalars().all()

        if not chunks:
            raise ContextNotFoundError("Tài liệu không có phân đoạn văn bản nào để truy xuất.")

        # 2. Check Vector Index Consistency between PostgreSQL and ChromaDB
        vector_count = self.chroma_svc.count_vectors(owner_id, document_id)
        if vector_count < len(chunks):
            logger.warning(
                f"Index Inconsistent: DB has {len(chunks)} chunks but ChromaDB has {vector_count} vectors."
            )
            raise IndexInconsistentError(
                f"Chỉ mục vector của tài liệu không nhất quán (CSDL có {len(chunks)} chunks nhưng chỉ mục có {vector_count} vectors). "
                f"Vui lòng thực hiện lập chỉ mục lại (retry-index)."
            )

        expected_ids = {chunk.vector_id for chunk in chunks}
        if expected_ids != self.chroma_svc.get_existing_vector_ids(owner_id, document_id):
            raise IndexInconsistentError()
        policy = analyze_sources(chunks)
        eligible = [chunk for chunk in chunks if policy[chunk.id]["generation_allowed_ranges"]]
        if not eligible:
            raise ContextNotFoundError("Học liệu chỉ có phần mục lục hoặc câu hỏi/bài tập có sẵn; không dùng làm nguồn sinh đề.")
        # 3. Plan topic queries
        topic_queries = self.planner.plan_topics(document, chunks)

        # 4. Multi-query broad retrieval across all chunks
        merged_candidates: Dict[uuid.UUID, RetrievedCandidate] = {}

        # If document has <= k chunks, consider all chunks
        effective_k = max(k, len(chunks)) if len(chunks) <= k else k

        for query_str in topic_queries:
            chapter_chunks = [chunk for chunk in eligible if policy[chunk.id]["chapter_title"] == query_str]
            search_chunks = chapter_chunks or eligible
            query_vector = await self.client_ai.get_embedding(query_str)
            candidates = self.chroma_svc.query_candidates(
                query_embedding=query_vector,
                owner_id=owner_id,
                document_id=document_id,
                n_results=effective_k,
                eligible_chunk_ids=[str(chunk.id) for chunk in search_chunks],
            )

            for cand in candidates:
                if cand.chunk_id not in policy or not policy[cand.chunk_id]["generation_allowed_ranges"]:
                    continue
                cand.metadata.update(policy[cand.chunk_id])
                if cand.chunk_id not in merged_candidates:
                    merged_candidates[cand.chunk_id] = cand
                else:
                    # Keep the highest similarity score
                    if cand.cosine_similarity > merged_candidates[cand.chunk_id].cosine_similarity:
                        merged_candidates[cand.chunk_id] = cand

        # 5. Check if any candidates retrieved
        if not merged_candidates:
            # Note: Do not infer that document lacks knowledge!
            raise ContextNotFoundError(
                "Chưa tìm được ngữ cảnh phù hợp cho yêu cầu tạo câu hỏi này; vui lòng kiểm tra chủ đề hoặc thử lại."
            )

        # 6. Rank by cosine similarity descending
        ranked_candidates = sorted(
            merged_candidates.values(),
            key=lambda c: c.cosine_similarity,
            reverse=True,
        )

        return ranked_candidates


broad_retriever = BroadRetriever()
