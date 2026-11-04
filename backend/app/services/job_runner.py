import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import logging
import random
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func

from app.core.config import settings
from app.core.database import get_session_factory
from app.models.answer import Answer
from app.models.chunk import DocumentChunk
from app.models.exam import Exam
from app.models.job import GenerationJob
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.schemas.question import GeneratedQuestion, allocate_questions_by_matrix
from app.services.llm_generator import LLMGenerator, QuotaExhaustedError, llm_generator
from app.services.rag.budget import token_budget_manager
from app.services.rag.retriever import broad_retriever, ContextNotFoundError, IndexInconsistentError
from app.services.question_quality import source_framing_duplicate
from app.services.verifier import DuplicateCheckError, EvidenceVerifier

logger = logging.getLogger(__name__)
GLOBAL_JOB_SEMAPHORE = asyncio.Semaphore(1)


def compute_request_hash(payload_dict: Dict[str, Any]) -> str:
    normalized = json.dumps(payload_dict, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def bound_batch_questions(questions: List[GeneratedQuestion], slot_count: int) -> tuple[List[GeneratedQuestion], int]:
    bounded = questions[:slot_count]
    return bounded, slot_count - len(bounded)


def _mcq_answer_positions(slots, rng=None) -> dict[int, int]:
    """Spread correct-option positions across the planned MCQ slots."""
    mcq_indices = [slot["slot_index"] for slot in slots if slot["question_type"] == "MCQ"]
    positions = [index % 4 for index in range(len(mcq_indices))]
    (rng or random.SystemRandom()).shuffle(positions)
    return dict(zip(mcq_indices, positions))


def _ordered_mcq_options(question: GeneratedQuestion, correct_position: int | None):
    if correct_position is None:
        return question.options
    correct = next(option for option in question.options if option.is_correct)
    distractors = [option for option in question.options if not option.is_correct]
    distractors.insert(correct_position, correct)
    return distractors


async def reconcile_interrupted_jobs_on_startup():
    async with get_session_factory()() as db:
        jobs = (await db.execute(select(GenerationJob).where(GenerationJob.status.in_(["QUEUED", "RUNNING"])))).scalars().all()
        for job in jobs:
            if job.cancel_requested_at is not None:
                job.status = "CANCELLED"
            elif job.valid_count == job.requested_count and job.valid_count > 0:
                job.status = "SUCCEEDED"
            else:
                job.status = "PARTIAL_FAILED" if job.valid_count else "FAILED"
                job.error_code = "PROCESS_INTERRUPTED"
                job.error_message = "Tiến trình backend bị gián đoạn; các câu đã lưu được bảo toàn."
            job.completed_at = datetime.now(timezone.utc)
        await db.commit()


async def _save_checkpoint(job_id, exam_id, questions, accepted_slots, processed_slots,
                           repair_count, provider_calls, batches, rejection_counts, scores, provider_events=None,
                           question_provenance=None, correct_positions=None):
    """Persist accepted questions and counters in one short transaction."""
    async with get_session_factory()() as db:
        job = await db.get(GenerationJob, job_id)
        if job.cancel_requested_at is not None:
            job.status = "CANCELLED"
            job.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return False
        for question in questions:
            question_id = uuid.uuid4()
            db.add(Question(id=question_id, exam_id=exam_id, question_type=question.question_type,
                            ability_level=question.ability_level, bloom_level=question.bloom_level,
                            stem=question.stem, order_index=question.slot_index))
            if question.question_type == "MCQ":
                options = _ordered_mcq_options(question, (correct_positions or {}).get(question.slot_index))
                for option_order, option in enumerate(options, 1):
                    db.add(Answer(question_id=question_id, answer_text=option.text, is_correct=option.is_correct,
                                  option_order=option_order,
                                  explanation=question.explanation if option.is_correct else None))
            else:
                db.add(Answer(question_id=question_id, answer_text=question.answer_text,
                              explanation=question.explanation,
                              rubric_json=[criterion.model_dump() for criterion in question.rubric]
                              if question.question_type == "ESSAY" else None))
            for source in question.sources:
                db.add(QuestionSource(question_id=question_id, chunk_id=source.chunk_id,
                                      evidence_start=source.evidence_start, evidence_end=source.evidence_end,
                                      evidence_quote=source.evidence_quote,
                                      retrieval_score=scores.get(source.chunk_id)))
        exam = await db.get(Exam, exam_id)
        exam.total_questions = len(accepted_slots)
        job.valid_count = len(accepted_slots)
        job.failed_count = len(processed_slots - accepted_slots)
        job.repair_count = repair_count
        job.attempt_count = provider_calls
        job.progress_percent = min(95, 20 + int(75 * len(processed_slots) / job.requested_count))
        job.checkpoint_json = {
            "exam_id": str(exam_id), "accepted_slot_indices": sorted(accepted_slots),
            "completed_batches": batches, "valid_questions": len(accepted_slots),
            "rejection_counts": dict(rejection_counts),
            "provider_events": provider_events or [],
            "question_provenance": question_provenance or [],
        }
        actual_models = {item["model"] for item in (question_provenance or [])}
        if actual_models:
            job.provider_model = next(iter(actual_models)) if len(actual_models) == 1 else "mixed"
        await db.commit()
        return True


async def _compact_question_order(db, exam_id):
    ordered = (await db.execute(
        select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index)
    )).scalars().all()
    if all(question.order_index == position for position, question in enumerate(ordered, 1)):
        return
    # The unique (exam_id, order_index) constraint is checked per UPDATE.
    # ORM flush order follows UUIDs, so move all rows above the current range
    # before assigning dense positions. Both moves commit with terminal status.
    offset = max(question.order_index for question in ordered) + len(ordered)
    for position, question in enumerate(ordered, 1):
        question.order_index = offset + position
    await db.flush()
    for position, question in enumerate(ordered, 1):
        question.order_index = position


async def _execute_generation_job(job_id: uuid.UUID, owner_id: uuid.UUID,
                                 custom_generator: Optional[LLMGenerator] = None,
                                 custom_verifier: Optional[EvidenceVerifier] = None):
    generator = custom_generator or llm_generator
    verifier = custom_verifier or EvidenceVerifier()
    async with GLOBAL_JOB_SEMAPHORE:
        async with get_session_factory()() as db:
            job = (await db.execute(select(GenerationJob).where(GenerationJob.id == job_id,
                                                               GenerationJob.owner_id == owner_id))).scalar_one_or_none()
            if not job or job.status != "QUEUED":
                return
            job.status, job.progress_percent = "RUNNING", 5
            await db.commit()
            config = job.request_config
            document_id = uuid.UUID(config["document_id"])
            total = int(config["question_count"])
            ability_distribution = config["ability_distribution"]
            try:
                slots = allocate_questions_by_matrix(total, ability_distribution, config["question_types"])
                for slot in slots:
                    slot["exam_profile"] = config.get("exam_profile", "BALANCED")
                candidates = await broad_retriever.retrieve_broad_context(
                    document_id=document_id, owner_id=owner_id, db=db,
                    candidate_k=settings.RETRIEVAL_CANDIDATE_K)
                selected, _ = token_budget_manager.select_context_chunks(candidates)
                if not selected:
                    raise ContextNotFoundError("Không có phân đoạn phù hợp với ngân sách token.")
                chunk_ids = [candidate.chunk_id for candidate in selected]
                chunks = (await db.execute(select(DocumentChunk).where(DocumentChunk.id.in_(chunk_ids)))).scalars().all()
                chunks_map = {chunk.id: chunk for chunk in chunks}
                if len(chunks_map) != len(set(chunk_ids)):
                    raise IndexInconsistentError()
                scores = {candidate.chunk_id: candidate.cosine_similarity for candidate in selected}
                chunks = [chunks_map[candidate.chunk_id] for candidate in selected]
                for candidate, chunk in zip(selected, chunks):
                    if "generation_allowed_ranges" in candidate.metadata:
                        chunk.generation_allowed_ranges = candidate.metadata["generation_allowed_ranges"]
            except Exception as exc:
                job.status = "FAILED"
                job.error_code = getattr(exc, "code", "RETRIEVAL_FAILED")
                job.error_message = "Không thể chuẩn bị ngữ cảnh sinh đề. Vui lòng kiểm tra học liệu/chỉ mục và thử lại."
                job.completed_at = datetime.now(timezone.utc)
                await db.commit()
                return
            job.progress_percent = 20
            exam_id = uuid.uuid4()
            db.add(Exam(id=exam_id, owner_id=owner_id, document_id=document_id, job_id=job_id,
                        title=f"Đề thi tự động - {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M')}",
                        total_questions=0, ability_distribution=ability_distribution, review_status="DRAFT"))
            await db.commit()

        accepted_slots, processed_slots = set(), set()
        accepted_questions = []
        correct_positions = _mcq_answer_positions(slots)
        existing_stems = []
        used_quotes = []
        slots = generator.plan_source_focus(slots, chunks)
        rejection_counts = Counter()
        repair_count = provider_calls = batches = 0
        provider_events, question_provenance = [], []
        stop_error = None
        cancelled = False

        # One initial pass and at most one supplemental pass for still-unfilled slots.
        batch_size = (settings.NINEROUTER_BATCH_SIZE
                      if settings.GENERATION_PRIMARY_PROVIDER == "ninerouter" and settings.NINEROUTER_API_KEY else 5)
        for generation_round in range(2):
            pending = [slot for slot in slots if slot["slot_index"] not in accepted_slots]
            if not pending or stop_error or cancelled:
                break
            if generation_round:
                pending = generator.plan_source_focus(pending, chunks, used_quotes)
            for offset in range(0, len(pending), batch_size):
                batch_slots = pending[offset:offset+batch_size]
                async with get_session_factory()() as db:
                    current = await db.get(GenerationJob, job_id)
                    if current.cancel_requested_at is not None:
                        current.status = "CANCELLED"
                        current.completed_at = datetime.now(timezone.utc)
                        await db.commit()
                        cancelled = True
                        break
                batch_questions = []
                try:
                    output = await generator.generate_questions(
                        slots=batch_slots, context_chunks=chunks, language=config.get("language", "vi"),
                        existing_stems=existing_stems)
                    batch_questions = output.questions
                    stop_error = getattr(generator, "last_stop_error", None)
                except Exception as exc:
                    code = getattr(exc, "code", type(exc).__name__)
                    rejection_counts[code] += len(batch_slots)
                    if isinstance(exc, QuotaExhaustedError) or code == "PROVIDER_UNAVAILABLE":
                        stop_error = exc
                    logger.warning("Generation batch rejected: code=%s slots=%s", code, len(batch_slots))
                repair_count += getattr(generator, "last_repair_count", 0)
                provider_calls += getattr(generator, "last_provider_call_count", 0)
                provider_events.extend(getattr(generator, "last_provider_events", []))
                for diagnostic in getattr(generator, "last_diagnostics", []):
                    rejection_counts[diagnostic["code"]] += 1
                batches += 1
                processed_slots.update(slot["slot_index"] for slot in batch_slots)

                remaining = {slot["slot_index"]: slot for slot in batch_slots}
                grounded = []
                for question in batch_questions:
                    slot = remaining.get(question.slot_index)
                    if question.slot_index is None:
                        slot = next((candidate for candidate in remaining.values()
                                     if candidate["question_type"] == question.question_type
                                     and candidate["ability_level"] == question.ability_level), None)
                    if (not slot or question.question_type != slot["question_type"]
                            or question.ability_level != slot["ability_level"]
                            or question.bloom_level not in slot["allowed_bloom_levels"]):
                        rejection_counts["SLOT_MISMATCH"] += 1
                        continue
                    question.slot_index = slot["slot_index"]
                    del remaining[question.slot_index]
                    verifier.align_quote_offsets(question, chunks_map)
                    valid, _ = verifier.verify_evidence_quote(question, chunks_map)
                    if valid:
                        grounded.append(question)
                    else:
                        rejection_counts["INVALID_EVIDENCE"] += 1
                if remaining:
                    rejection_counts["MISSING_SLOT_OUTPUT"] += len(remaining)

                saved = []
                if grounded:
                    try:
                        duplicate_flags = await verifier.check_duplicate_questions(grounded, existing_stems)
                    except DuplicateCheckError:
                        rejection_counts["DUPLICATE_CHECK_FAILED"] += len(grounded)
                        duplicate_flags = []
                    for question, duplicate in zip(grounded, duplicate_flags):
                        if duplicate:
                            rejection_counts["DUPLICATE_QUESTION"] += 1
                        elif any(source_framing_duplicate(question, prior)
                                 for prior in accepted_questions + saved):
                            rejection_counts["DUPLICATE_SOURCE_FRAMING"] += 1
                        else:
                            saved.append(question)
                            accepted_slots.add(question.slot_index)
                            existing_stems.append(question.stem)
                            used_quotes.extend(source.evidence_quote for source in question.sources)
                accepted_questions.extend(saved)
                checkpoint_ok = await _save_checkpoint(
                    job_id, exam_id, saved, accepted_slots, processed_slots, repair_count,
                    provider_calls, batches, rejection_counts, scores, provider_events,
                    question_provenance + [item for item in getattr(generator, "last_question_provenance", [])
                                           if item["slot_index"] in {q.slot_index for q in saved}],
                    correct_positions)
                question_provenance.extend(item for item in getattr(generator, "last_question_provenance", [])
                                           if item["slot_index"] in {q.slot_index for q in saved})
                if not checkpoint_ok:
                    cancelled = True
                    break
                if stop_error:
                    break

        async with get_session_factory()() as db:
            job = await db.get(GenerationJob, job_id)
            # Late repair may fill an earlier Bloom slot. Keep the paper in
            # planned order, then close gaps left by unfilled slots.
            exam = (await db.execute(select(Exam).where(Exam.job_id == job_id))).scalar_one_or_none()
            if exam is not None:
                await _compact_question_order(db, exam.id)
            if not cancelled:
                job.valid_count = len(accepted_slots)
                job.failed_count = total - len(accepted_slots)
                job.progress_percent = 100
                if job.cancel_requested_at is not None:
                    job.status = "CANCELLED"
                elif job.valid_count == total:
                    job.status = "SUCCEEDED"
                else:
                    job.status = "PARTIAL_FAILED" if job.valid_count else "FAILED"
                    job.error_code = getattr(stop_error, "code", None) or ("PARTIAL_RESULTS" if job.valid_count else "NO_VALID_QUESTIONS")
                    job.error_message = f"Đã lưu {job.valid_count}/{total} câu hợp lệ; các câu còn thiếu chưa vượt qua kiểm chứng."
                job.completed_at = datetime.now(timezone.utc)
            await db.commit()


async def execute_generation_job(job_id: uuid.UUID, owner_id: uuid.UUID,
                                 custom_generator: Optional[LLMGenerator] = None,
                                 custom_verifier: Optional[EvidenceVerifier] = None):
    """Keep an unexpected worker error from leaving a checkpoint RUNNING forever."""
    try:
        await _execute_generation_job(job_id, owner_id, custom_generator, custom_verifier)
    except Exception as error:
        logger.error("Generation worker failed: job=%s code=%s", job_id, type(error).__name__)
        try:
            async with get_session_factory()() as db:
                job = await db.get(GenerationJob, job_id)
                if (job is None or job.owner_id != owner_id
                        or job.status in {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}):
                    return
                saved = (await db.execute(select(func.count(Question.id)).join(
                    Exam, Question.exam_id == Exam.id).where(Exam.job_id == job_id))).scalar_one()
                job.valid_count = saved
                job.failed_count = max(0, job.requested_count - saved)
                job.status = ("CANCELLED" if job.cancel_requested_at else
                              "PARTIAL_FAILED" if saved else "FAILED")
                job.error_code = "GENERATION_INTERNAL_ERROR"
                job.error_message = "Tác vụ gặp lỗi nội bộ; các câu đã lưu được bảo toàn. Vui lòng kiểm tra bản nháp trước khi tạo yêu cầu mới."
                job.progress_percent = 100
                job.completed_at = datetime.now(timezone.utc)
                await db.commit()
        except Exception as persistence_error:
            logger.error("Cannot persist failed generation state: job=%s code=%s",
                         job_id, type(persistence_error).__name__)
