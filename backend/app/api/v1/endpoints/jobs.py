import uuid
from typing import Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, Request, BackgroundTasks, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AppException
from app.core.rate_limiter import limiter
from app.models.user import User
from app.models.document import Document
from app.models.job import GenerationJob
from app.models.document_association import JobDocument
from app.schemas.job import (
    CreateGenerationJobRequest,
    GenerationJobResponse,
    CreateJobSuccessResponse,
    canonical_generation_config,
    generation_document_ids,
)
from app.api.deps import get_current_active_user, verify_owner
from app.services.job_runner import (
    compute_request_hash,
    execute_generation_job,
)

router = APIRouter()


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(settings.RATE_LIMIT_GENERATION)
async def create_generation_job(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    payload: CreateGenerationJobRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    if not idempotency_key or len(idempotency_key.strip()) < 8 or len(idempotency_key.strip()) > 100:
        raise AppException(
            status_code=422,
            code="INVALID_IDEMPOTENCY_KEY",
            message="Header Idempotency-Key bắt buộc phải có độ dài từ 8 đến 100 ký tự.",
        )

    # Lock the same document rows used by deletion/reindexing until source
    # associations and the queued job have committed together.
    request_config = canonical_generation_config(payload.model_dump(mode="json"))
    document_ids = generation_document_ids(request_config)
    stmt = select(Document).where(
        Document.id.in_(document_ids),
        Document.owner_id == current_user.id,
        Document.deleted_at.is_(None),
    ).order_by(Document.id).with_for_update()
    res = await db.execute(stmt)
    documents = res.scalars().all()

    if len(documents) != len(document_ids):
        raise AppException(
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
            message="Tài liệu không tồn tại hoặc bạn không có quyền truy cập.",
        )

    not_ready = next((document for document in documents if document.status != "READY"), None)
    if not_ready:
        raise AppException(
            status_code=409,
            code="DOCUMENT_NOT_READY",
            message=f"Tài liệu chưa sẵn sàng để sinh đề (trạng thái hiện tại: {not_ready.status}).",
            details={"document_id": str(not_ready.id), "current_status": not_ready.status},
        )

    req_hash = compute_request_hash(request_config)

    # 2. Idempotency Check
    job_stmt = select(GenerationJob).where(
        GenerationJob.owner_id == current_user.id,
        GenerationJob.idempotency_key == idempotency_key,
    )
    job_res = await db.execute(job_stmt)
    existing_job = job_res.scalar_one_or_none()

    if existing_job:
        historical_match = (existing_job.request_hash == req_hash or
                            compute_request_hash(canonical_generation_config(existing_job.request_config)) == req_hash)
        if not historical_match:
            raise AppException(
                status_code=409,
                code="IDEMPOTENCY_CONFLICT",
                message="Khóa Idempotency-Key này đã được sử dụng với cấu hình yêu cầu khác.",
            )

        # Same key and same payload: return existing job
        is_terminal = existing_job.status in ["SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"]
        resp_status = status.HTTP_200_OK if is_terminal else status.HTTP_202_ACCEPTED
        response.headers["Location"] = f"{settings.API_V1_STR}/generation-jobs/{existing_job.id}"
        return JSONResponse(
            status_code=resp_status,
            headers={"Location": f"{settings.API_V1_STR}/generation-jobs/{existing_job.id}"},
            content={
                "job_id": str(existing_job.id),
                "status": existing_job.status,
                "requested_count": existing_job.requested_count,
                "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
            },
        )

    # 3. Create new Job
    job_id = uuid.uuid4()
    new_job = GenerationJob(
        id=job_id,
        owner_id=current_user.id,
        document_id=document_ids[0],
        idempotency_key=idempotency_key,
        status="QUEUED",
        progress_percent=0,
        requested_count=payload.question_count,
        valid_count=0,
        failed_count=0,
        provider_model=(settings.APIVN_GENERATION_MODEL if settings.GENERATION_PRIMARY_PROVIDER == "apivn"
                        else settings.NINEROUTER_GENERATION_MODEL
                        if settings.GENERATION_PRIMARY_PROVIDER == "ninerouter" and settings.NINEROUTER_API_KEY
                        else settings.GEMINI_GENERATION_MODEL),
        request_config=request_config,
        request_hash=req_hash,
    )
    db.add(new_job)
    await db.flush()
    db.add_all([JobDocument(job_id=job_id, document_id=value) for value in document_ids])
    await db.commit()

    # 4. Schedule background runner
    background_tasks.add_task(execute_generation_job, job_id, current_user.id)

    response.headers["Location"] = f"{settings.API_V1_STR}/generation-jobs/{job_id}"
    return {
        "job_id": job_id,
        "status": "QUEUED",
        "requested_count": payload.question_count,
        "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
    }


@router.get(
    "/{job_id}",
    response_model=GenerationJobResponse,
)
async def get_generation_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(GenerationJob).where(GenerationJob.id == job_id)
    res = await db.execute(stmt)
    job = res.scalar_one_or_none()

    if not job:
        raise AppException(
            status_code=404,
            code="JOB_NOT_FOUND",
            message="Không tìm thấy tác vụ sinh đề.",
        )

    verify_owner(job.owner_id, current_user)

    exam_id = None
    if job.checkpoint_json and "exam_id" in job.checkpoint_json:
        try:
            exam_id = uuid.UUID(job.checkpoint_json["exam_id"])
        except Exception:
            pass

    return GenerationJobResponse(
        job_id=job.id,
        status=job.status,
        requested_count=job.requested_count,
        valid_count=job.valid_count,
        failed_count=job.failed_count,
        progress_percent=job.progress_percent,
        error_code=job.error_code,
        error_message=job.error_message,
        exam_id=exam_id,
        next_retry_at=job.next_retry_at,
        created_at=job.created_at,
        completed_at=job.completed_at,
        document_ids=generation_document_ids({**job.request_config, "document_id": str(job.document_id)}),
    )


@router.post(
    "/{job_id}/cancel",
)
async def cancel_generation_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(GenerationJob).where(GenerationJob.id == job_id)
    res = await db.execute(stmt)
    job = res.scalar_one_or_none()

    if not job:
        raise AppException(
            status_code=404,
            code="JOB_NOT_FOUND",
            message="Không tìm thấy tác vụ sinh đề.",
        )

    verify_owner(job.owner_id, current_user)

    if job.status in ["SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"]:
        raise AppException(
            status_code=409,
            code="JOB_ALREADY_COMPLETED",
            message=f"Không thể hủy tác vụ đã kết thúc (trạng thái hiện tại: {job.status}).",
        )

    if job.status == "QUEUED":
        job.status = "CANCELLED"
        job.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return JSONResponse(status_code=200, content={"message": "Đã hủy tác vụ thành công.", "status": "CANCELLED"})

    # If RUNNING: mark cancellation request
    job.cancel_requested_at = datetime.now(timezone.utc)
    await db.commit()
    return JSONResponse(status_code=202, content={"message": "Đang chờ tiến trình dừng lại an toàn.", "status": "CANCELLING"})
