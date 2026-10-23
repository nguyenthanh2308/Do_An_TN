import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_session_factory
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.services.extractor import extract_content
from app.services.chunker import split_text_hierarchical
from app.services.chroma import chroma_service, ChromaService
from app.services.ai_client import ai_client, AIClient, AIClientError

logger = logging.getLogger(__name__)


async def run_ingestion_pipeline(document_id: uuid.UUID, owner_id: uuid.UUID,
                                 db: Optional[AsyncSession] = None,
                                 custom_ai_client: Optional[AIClient] = None,
                                 custom_chroma_service: Optional[ChromaService] = None) -> Document:
    """Checkpoint immutable chunks and each vector batch; retries preserve citation IDs."""
    client_ai = custom_ai_client or ai_client
    chroma_svc = custom_chroma_service or chroma_service
    session = db if db is not None else get_session_factory()()
    try:
        doc = (await session.execute(select(Document).where(
            Document.id == document_id, Document.owner_id == owner_id))).scalar_one_or_none()
        if doc is None:
            return None
        # Extraction is CPU/blocking work. Do not hold an open DB transaction while it runs.
        path, file_type = doc.file_path, doc.file_type
        await session.commit()
        try:
            file_bytes = await asyncio.to_thread(Path(path).read_bytes)
            extracted = await asyncio.to_thread(extract_content, file_type, file_bytes)
        except Exception:
            doc.status = "EXTRACTION_FAILED"
            doc.extraction_error = "Không đọc hoặc bóc tách được tệp học liệu."
            await session.commit()
            return doc
        doc.page_count = extracted.page_count
        if extracted.non_whitespace_char_count < settings.MIN_VALID_EXTRACTED_CHARS:
            doc.status = "EXTRACTION_FAILED"
            doc.extraction_error = (
                f"Tài liệu trích xuất được {extracted.non_whitespace_char_count} ký tự hợp lệ "
                f"(dưới ngưỡng tối thiểu {settings.MIN_VALID_EXTRACTED_CHARS} ký tự) "
                "hoặc là bản scan không có text layer.")
            await session.commit()
            return doc
        results = await asyncio.to_thread(
            split_text_hierarchical, raw_text=extracted.raw_text,
            target_tokens=settings.CHUNK_TARGET_TOKENS,
            overlap_tokens=settings.CHUNK_OVERLAP_TOKENS, page_spans=extracted.page_spans)
        if not results:
            doc.status = "EXTRACTION_FAILED"
            doc.extraction_error = "Không thể phân đoạn văn bản thành chunks hợp lệ."
            await session.commit()
            return doc
        chunks = list((await session.execute(select(DocumentChunk).where(
            DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index))).scalars())
        if chunks:
            matches = len(chunks) == len(results) and all(
                c.chunk_index == r.chunk_index and c.content_sha256 == r.content_sha256
                and c.char_start == r.char_start and c.char_end == r.char_end
                and c.embedding_model == settings.GEMINI_EMBEDDING_MODEL
                and c.embedding_dimension == settings.EMBEDDING_DIMENSION
                for c, r in zip(chunks, results))
            if not matches:
                raise AIClientError("CHUNK_MANIFEST_MISMATCH: Không tự ghi đè các chunk đã tồn tại.")
        else:
            for result in results:
                chunk_id = uuid.uuid4()
                item = DocumentChunk(
                    id=chunk_id, document_id=document_id, chunk_index=result.chunk_index,
                    content=result.content, token_count=result.token_count,
                    token_count_is_estimate=result.token_count_is_estimate,
                    page_start=result.page_start, page_end=result.page_end,
                    char_start=result.char_start, char_end=result.char_end,
                    content_sha256=result.content_sha256, vector_id=str(chunk_id),
                    embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                    embedding_dimension=settings.EMBEDDING_DIMENSION)
                session.add(item)
                chunks.append(item)
        doc.status, doc.extraction_error = "PROCESSING", None
        await session.commit()
        indexed_ids = await asyncio.to_thread(chroma_svc.get_existing_vector_ids, owner_id, document_id)
        pending = [c for c in chunks if c.vector_id not in indexed_ids]
        for offset in range(0, len(pending), settings.EMBEDDING_BATCH_SIZE):
            batch = pending[offset:offset + settings.EMBEDDING_BATCH_SIZE]
            vectors = await client_ai.get_embeddings_batch([c.content for c in batch])
            if len(vectors) != len(batch) or any(len(v) != settings.EMBEDDING_DIMENSION for v in vectors):
                raise AIClientError("Số lượng hoặc số chiều embedding không hợp lệ.")
            await asyncio.to_thread(chroma_svc.upsert_chunks, batch, vectors, owner_id)
            for item in batch:
                item.indexed_at = datetime.now(timezone.utc)
            await session.commit()
            logger.info("Index checkpoint document=%s completed=%s total=%s", document_id,
                        len(chunks) - len(pending) + min(offset + len(batch), len(pending)), len(chunks))
        indexed_ids = await asyncio.to_thread(chroma_svc.get_existing_vector_ids, owner_id, document_id)
        if {c.vector_id for c in chunks} != set(indexed_ids):
            raise AIClientError("INDEX_INCONSISTENT: Chỉ mục không khớp manifest của tài liệu.")
        now = datetime.now(timezone.utc)
        for item in chunks:
            item.indexed_at = item.indexed_at or now
        doc.status, doc.extraction_error, doc.indexed_at = "READY", None, now
        await session.commit()
        await session.refresh(doc)
        return doc
    except Exception as error:
        # Never expose provider payloads, credentials, filesystem paths, or full extracted text.
        message = str(error) if isinstance(error, AIClientError) else "Lập chỉ mục thất bại; có thể thử lại từ checkpoint."
        logger.error("Index failed document=%s error_type=%s", document_id, type(error).__name__)
        await session.rollback()
        failed = (await session.execute(select(Document).where(
            Document.id == document_id, Document.owner_id == owner_id))).scalar_one_or_none()
        if failed:
            failed.status, failed.extraction_error = "ERROR", message
            await session.commit()
        raise
    finally:
        if db is None:
            await session.close()
