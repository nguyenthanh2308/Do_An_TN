import uuid
from typing import Optional, List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.errors import AppException
from app.models.user import User
from app.models.exam import Exam
from app.models.question import Question
from app.models.answer import Answer
from app.models.question_source import QuestionSource
from app.models.chunk import DocumentChunk
from app.models.document_association import ExamDocument
from app.schemas.exam import (
    ExamSummaryResponse,
    ExamDetailResponse,
    UpdateExamRequest,
    ReviewExamRequest,
)
from app.schemas.common import PaginatedResponse
from app.schemas.question import closed_book_violation
from app.api.deps import get_current_active_user, verify_owner
from app.services.exporter import exporter_service

router = APIRouter()


def _detail_query(exam_id):
    return select(Exam).where(Exam.id == exam_id).options(
        selectinload(Exam.document),
        selectinload(Exam.document_links).selectinload(ExamDocument.document),
        selectinload(Exam.questions).selectinload(Question.answers),
        selectinload(Exam.questions).selectinload(Question.sources)
        .selectinload(QuestionSource.chunk).selectinload(DocumentChunk.document),
    )


def _detail_response(exam):
    # Read only eager-loaded relationships; serialization must not trigger
    # async lazy loads. Historical soft-deleted documents retain their titles.
    result = ExamDetailResponse.model_validate(exam).model_dump()
    documents = {link.document_id: link.document for link in exam.document_links}
    documents.setdefault(exam.document_id, exam.document)
    ordered = sorted(documents, key=str)
    result["document_ids"] = ordered
    result["selected_documents"] = [{"id": value, "title": documents[value].title} for value in ordered]
    for serialized_question, question in zip(result["questions"], exam.questions):
        for serialized_source, source in zip(serialized_question["sources"], question.sources):
            serialized_source["document_id"] = source.chunk.document_id
            serialized_source["document_title"] = source.chunk.document.title
    return result


def _ensure_closed_book(exam: Exam) -> None:
    """Reject obvious references to material not printed on the exam paper."""
    for question in exam.questions:
        options = [answer.answer_text for answer in question.answers] if question.question_type == "MCQ" else []
        if closed_book_violation(question.stem, options):
            raise AppException(
                status_code=409,
                code="QUESTION_REQUIRES_MATERIAL",
                message=f"Câu hỏi số {question.order_index} tham chiếu học liệu không có trong đề. Hãy sửa rồi duyệt lại.",
                details={"question_index": question.order_index},
            )


@router.get(
    "",
    response_model=PaginatedResponse[ExamSummaryResponse],
)
async def list_exams(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    count_stmt = select(func.count(Exam.id)).where(Exam.owner_id == current_user.id)
    total_res = await db.execute(count_stmt)
    total = total_res.scalar_one()

    offset = (page - 1) * page_size
    stmt = (
        select(Exam)
        .where(Exam.owner_id == current_user.id)
        .order_by(Exam.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    res = await db.execute(stmt)
    items = res.scalars().all()

    return PaginatedResponse(
        items=[ExamSummaryResponse.model_validate(e) for e in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{exam_id}",
    response_model=ExamDetailResponse,
)
async def get_exam_detail(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = _detail_query(exam_id)
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()

    if not exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(exam.owner_id, current_user)
    return _detail_response(exam)


@router.put(
    "/{exam_id}",
    response_model=ExamDetailResponse,
)
async def update_exam(
    exam_id: uuid.UUID,
    payload: UpdateExamRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = _detail_query(exam_id)
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()

    if not exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(exam.owner_id, current_user)

    # Optimistic Concurrency Control
    time_diff = abs((exam.updated_at - payload.expected_updated_at).total_seconds())
    if time_diff > 1.0:
        raise AppException(
            status_code=409,
            code="OPTIMISTIC_CONCURRENCY_CONFLICT",
            message="Đề thi đã được chỉnh sửa bởi phiên làm việc khác. Vui lòng tải lại trước khi cập nhật.",
            details={
                "server_updated_at": exam.updated_at.isoformat(),
                "expected_updated_at": payload.expected_updated_at.isoformat(),
            },
        )

    if payload.title and payload.title.strip():
        exam.title = payload.title.strip()

    if payload.questions:
        q_map = {q.id: q for q in exam.questions}
        for u_item in payload.questions:
            q_obj = q_map.get(u_item.id)
            if q_obj:
                if u_item.stem is not None:
                    q_obj.stem = u_item.stem
                if u_item.ability_level is not None:
                    q_obj.ability_level = u_item.ability_level
                if u_item.bloom_level is not None:
                    q_obj.bloom_level = u_item.bloom_level

    # Any modification automatically downgrades status to DRAFT
    exam.review_status = "DRAFT"
    exam.updated_at = datetime.now(timezone.utc)

    await db.commit()

    # Re-fetch with eager loaded relationships to return serialized response cleanly
    stmt_reload = _detail_query(exam_id)
    res_reload = await db.execute(stmt_reload)
    return _detail_response(res_reload.scalar_one())


@router.post(
    "/{exam_id}/review",
    response_model=ExamDetailResponse,
)
async def review_exam(
    exam_id: uuid.UUID,
    payload: ReviewExamRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = _detail_query(exam_id)
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()

    if not exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(exam.owner_id, current_user)

    # Optimistic Concurrency Control
    time_diff = abs((exam.updated_at - payload.expected_updated_at).total_seconds())
    if time_diff > 1.0:
        raise AppException(
            status_code=409,
            code="OPTIMISTIC_CONCURRENCY_CONFLICT",
            message="Đề thi đã bị thay đổi trước khi bấm duyệt. Vui lòng kiểm tra lại nội dung mới nhất.",
            details={
                "server_updated_at": exam.updated_at.isoformat(),
                "expected_updated_at": payload.expected_updated_at.isoformat(),
            },
        )

    if not exam.questions:
        raise AppException(
            status_code=409,
            code="EMPTY_EXAM",
            message="Không thể duyệt đề thi không có câu hỏi nào.",
        )

    # Check that all questions have at least one source
    for q in exam.questions:
        if not q.sources:
            raise AppException(
                status_code=409,
                code="QUESTION_MISSING_SOURCE",
                message=f"Câu hỏi số {q.order_index} thiếu chứng cứ trích dẫn nguồn.",
            )

    _ensure_closed_book(exam)

    exam.review_status = "REVIEWED"
    exam.updated_at = datetime.now(timezone.utc)

    await db.commit()

    # Re-fetch with eager loaded relationships to return serialized response cleanly
    stmt_reload = _detail_query(exam_id)
    res_reload = await db.execute(stmt_reload)
    return _detail_response(res_reload.scalar_one())


@router.post(
    "/{exam_id}/copy",
    response_model=ExamSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def copy_exam(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = _detail_query(exam_id)
    res = await db.execute(stmt)
    original_exam = res.scalar_one_or_none()

    if not original_exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(original_exam.owner_id, current_user)

    new_exam_id = uuid.uuid4()
    cloned_exam = Exam(
        id=new_exam_id,
        owner_id=current_user.id,
        document_id=original_exam.document_id,
        job_id=None,  # Cloned exam is decoupled from the background generation job
        title=f"Bản sao của {original_exam.title}",
        total_questions=original_exam.total_questions,
        ability_distribution=original_exam.ability_distribution,
        review_status="DRAFT",  # Cloned exam always starts as DRAFT
    )
    db.add(cloned_exam)
    await db.flush()
    selected_ids = {link.document_id for link in original_exam.document_links} | {original_exam.document_id}
    db.add_all([ExamDocument(exam_id=new_exam_id, document_id=value) for value in selected_ids])

    # Clone all questions, answers, and sources
    for q in original_exam.questions:
        new_q_id = uuid.uuid4()
        cloned_q = Question(
            id=new_q_id,
            exam_id=new_exam_id,
            question_type=q.question_type,
            ability_level=q.ability_level,
            bloom_level=q.bloom_level,
            stem=q.stem,
            order_index=q.order_index,
        )
        db.add(cloned_q)

        for ans in q.answers:
            cloned_ans = Answer(
                id=uuid.uuid4(),
                question_id=new_q_id,
                answer_text=ans.answer_text,
                is_correct=ans.is_correct,
                option_order=ans.option_order,
                explanation=ans.explanation,
                rubric_json=ans.rubric_json,
            )
            db.add(cloned_ans)

        for src in q.sources:
            cloned_src = QuestionSource(
                question_id=new_q_id,
                chunk_id=src.chunk_id,
                evidence_start=src.evidence_start,
                evidence_end=src.evidence_end,
                evidence_quote=src.evidence_quote,
                retrieval_score=src.retrieval_score,
            )
            db.add(cloned_src)

    await db.commit()
    cloned = (await db.execute(_detail_query(new_exam_id))).scalar_one()
    return _detail_response(cloned)


@router.delete(
    "/{exam_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_exam(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Exam).where(Exam.id == exam_id)
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()

    if not exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(exam.owner_id, current_user)

    await db.delete(exam)
    await db.commit()
    return None


@router.get(
    "/{exam_id}/export",
)
async def export_exam(
    exam_id: uuid.UUID,
    format: str = Query(..., pattern="^(pdf|docx)$"),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Exam)
        .where(Exam.id == exam_id)
        .options(
            selectinload(Exam.questions)
            .selectinload(Question.answers),
            selectinload(Exam.questions)
            .selectinload(Question.sources),
        )
    )
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()

    if not exam:
        raise AppException(
            status_code=404,
            code="EXAM_NOT_FOUND",
            message="Không tìm thấy đề thi.",
        )

    verify_owner(exam.owner_id, current_user)

    # Strictly require REVIEWED status
    if exam.review_status != "REVIEWED":
        raise AppException(
            status_code=409,
            code="EXAM_NOT_REVIEWED",
            message="Đề thi chưa được duyệt (REVIEWED). Vui lòng hoàn tất kiểm duyệt trước khi xuất bản.",
            details={"current_review_status": exam.review_status},
        )

    _ensure_closed_book(exam)

    if format == "docx":
        stream = exporter_service.export_docx(exam)
        filename = f"de_thi_{exam.id}.docx"
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif format == "pdf":
        stream = exporter_service.export_pdf(exam)
        filename = f"de_thi_{exam.id}.pdf"
        media_type = "application/pdf"
    else:
        raise AppException(
            status_code=422,
            code="UNSUPPORTED_FORMAT",
            message="Chỉ hỗ trợ xuất định dạng docx hoặc pdf.",
        )

    return StreamingResponse(
        stream,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
