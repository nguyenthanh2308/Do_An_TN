import os
import uuid
from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request, UploadFile, File, Form, Query, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AppException
from app.core.rate_limiter import limiter
from app.models.user import User
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.job import GenerationJob
from app.models.document_association import JobDocument
from app.schemas.document import DocumentUploadResponse, DocumentResponse, DocumentChunkResponse
from app.schemas.common import PaginatedResponse
from app.api.deps import get_current_active_user, verify_owner
from app.services.extractor import detect_file_type, compute_sha256
from app.services.ingestion import run_ingestion_pipeline
from app.services.chroma import chroma_service

router = APIRouter()


async def _ensure_not_active_source(document_id: uuid.UUID, owner_id: uuid.UUID, db: AsyncSession) -> None:
    active = await db.execute(select(GenerationJob.id).where(
        GenerationJob.owner_id == owner_id,
        GenerationJob.status.in_(["QUEUED", "RUNNING"]),
        or_(GenerationJob.document_id == document_id,
            GenerationJob.id.in_(select(JobDocument.job_id).where(JobDocument.document_id == document_id))),
    ).limit(1))
    if active.scalar_one_or_none():
        raise AppException(status_code=409, code="DOCUMENT_IN_USE",
                           message="Tài liệu đang được dùng trong tác vụ sinh đề; hãy chờ hoặc hủy tác vụ trước.")


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(settings.RATE_LIMIT_UPLOAD)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    # 1. Read file bytes
    file_bytes = await file.read()
    file_size = len(file_bytes)

    if file_size == 0:
        raise AppException(
            status_code=422,
            code="EMPTY_FILE",
            message="Tệp tải lên không được rỗng.",
        )

    # 2. Check file size (<= 20 MiB = 20,971,520 bytes)
    if file_size > settings.MAX_DOCUMENT_SIZE_BYTES:
        raise AppException(
            status_code=413,
            code="FILE_TOO_LARGE",
            message="Dung lượng tệp vượt quá giới hạn 20 MiB cho phép.",
            details={"file_size_bytes": file_size, "max_allowed_bytes": settings.MAX_DOCUMENT_SIZE_BYTES},
        )

    # 3. Detect and validate file type & magic bytes
    try:
        detected_type = detect_file_type(file.filename or "", file_bytes)
    except Exception as e:
        raise AppException(
            status_code=415,
            code="UNSUPPORTED_MEDIA_TYPE",
            message=str(e),
        )

    # 4. Compute SHA-256 and check duplicate within owner's active documents
    content_hash = compute_sha256(file_bytes)
    stmt = select(Document).where(
        Document.owner_id == current_user.id,
        Document.content_sha256 == content_hash,
        Document.deleted_at.is_(None),
    )
    res = await db.execute(stmt)
    if res.scalar_one_or_none():
        raise AppException(
            status_code=409,
            code="DUPLICATE_DOCUMENT",
            message="Học liệu này đã tồn tại trong danh mục của bạn (trùng lặp nội dung SHA-256).",
        )

    # 5. Save file to disk
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    doc_id = uuid.uuid4()
    doc_filename = f"{doc_id}.{detected_type}"
    saved_file_path = os.path.join(settings.UPLOAD_DIR, doc_filename)

    with open(saved_file_path, "wb") as f:
        f.write(file_bytes)

    # 6. Create Document record in PostgreSQL
    doc_title = title.strip() if title and title.strip() else (file.filename or "Tài liệu học liệu")
    document = Document(
        id=doc_id,
        owner_id=current_user.id,
        title=doc_title,
        file_type=detected_type,
        file_path=saved_file_path,
        file_size_bytes=file_size,
        content_sha256=content_hash,
        page_count=0,
        status="PROCESSING",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    # 7. Schedule background ingestion task
    background_tasks.add_task(run_ingestion_pipeline, doc_id, current_user.id)

    return DocumentUploadResponse(
        document_id=document.id,
        status=document.status,
        title=document.title,
        file_type=document.file_type,
        file_size_bytes=document.file_size_bytes,
    )


@router.get(
    "",
    response_model=PaginatedResponse[DocumentResponse],
)
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    count_stmt = select(func.count(Document.id)).where(
        Document.owner_id == current_user.id,
        Document.deleted_at.is_(None),
    )
    total_res = await db.execute(count_stmt)
    total = total_res.scalar_one()

    offset = (page - 1) * page_size
    stmt = (
        select(Document)
        .where(
            Document.owner_id == current_user.id,
            Document.deleted_at.is_(None),
        )
        .order_by(Document.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    res = await db.execute(stmt)
    items = res.scalars().all()

    return PaginatedResponse(
        items=[DocumentResponse.model_validate(d) for d in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
async def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    res = await db.execute(stmt)
    doc = res.scalar_one_or_none()

    if not doc:
        raise AppException(
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
            message="Tài liệu không tồn tại.",
        )

    verify_owner(doc.owner_id, current_user)
    return doc


@router.get(
    "/{document_id}/chunks",
    response_model=PaginatedResponse[DocumentChunkResponse],
)
async def get_document_chunks(
    document_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
    res = await db.execute(stmt)
    doc = res.scalar_one_or_none()

    if not doc:
        raise AppException(
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
            message="Tài liệu không tồn tại.",
        )

    verify_owner(doc.owner_id, current_user)

    count_stmt = select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
    total_res = await db.execute(count_stmt)
    total = total_res.scalar_one()

    offset = (page - 1) * page_size
    chunk_stmt = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .offset(offset)
        .limit(page_size)
    )
    chunks_res = await db.execute(chunk_stmt)
    chunks = chunks_res.scalars().all()

    return PaginatedResponse(
        items=[DocumentChunkResponse.model_validate(c) for c in chunks],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/{document_id}/retry-index",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_index_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)).with_for_update()
    res = await db.execute(stmt)
    doc = res.scalar_one_or_none()

    if not doc:
        raise AppException(
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
            message="Tài liệu không tồn tại.",
        )

    verify_owner(doc.owner_id, current_user)

    await _ensure_not_active_source(doc.id, current_user.id, db)

    # Only allowed when status is ERROR or EXTRACTION_FAILED
    if doc.status in ["READY", "PROCESSING"]:
        raise AppException(
            status_code=409,
            code="INVALID_STATE_FOR_RETRY",
            message=f"Không thể lập chỉ mục lại khi tài liệu đang ở trạng thái {doc.status}.",
            details={"current_status": doc.status},
        )

    doc.status = "PROCESSING"
    doc.extraction_error = None
    await db.commit()

    background_tasks.add_task(run_ingestion_pipeline, doc.id, current_user.id)

    return DocumentUploadResponse(
        document_id=doc.id,
        status=doc.status,
        title=doc.title,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)).with_for_update()
    res = await db.execute(stmt)
    doc = res.scalar_one_or_none()

    if not doc:
        raise AppException(
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
            message="Tài liệu không tồn tại.",
        )

    verify_owner(doc.owner_id, current_user)

    await _ensure_not_active_source(doc.id, current_user.id, db)

    # Soft delete in PostgreSQL (so existing question_sources remain valid)
    doc.deleted_at = datetime.now(timezone.utc)
    await db.commit()

    # Immediate purge from ChromaDB index so it is excluded from all future vector retrieval
    chroma_service.delete_document_vectors(current_user.id, doc.id)

    return None
