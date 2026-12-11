import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
from itertools import groupby
import json
import logging
import random
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func

from app.core.config import settings
from app.core.database import get_session_factory
from app.models.answer import Answer
from app.models.chunk import DocumentChunk
from app.models.exam import Exam
from app.models.document import Document
from app.models.document_association import ExamDocument
from app.models.job import GenerationJob
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.schemas.question import GeneratedQuestion, allocate_questions_by_matrix
from app.schemas.job import generation_document_ids
from app.services.llm_generator import (GenerationError, LLMGenerator, QuotaExhaustedError,
                                        llm_generator, sanitize_repair_feedback)
from app.services.rag import source_policy
from app.services.rag.budget import token_budget_manager
from app.services.rag.retriever import broad_retriever, ContextNotFoundError, IndexInconsistentError
from app.services.question_quality import source_can_anchor_question, source_framing_duplicate
from app.services.verifier import DuplicateCheckError, EvidenceVerifier

logger = logging.getLogger(__name__)
GLOBAL_JOB_SEMAPHORE = asyncio.Semaphore(1)


def ensure_source_coverage(generator: LLMGenerator, chunks: list[DocumentChunk], requested: int) -> None:
    """Reject a paper that would need to recycle unsupported or repeated facts."""
    catalog = generator._build_evidence_catalog(chunks)
    anchors = {" ".join(source["evidence_quote"].casefold().split())
               for source in catalog.values()
               if source_can_anchor_question(source["evidence_quote"])}
    # Small quizzes can test a rich fact from more than one angle. This guard
    # only rejects large papers whose selected evidence is plainly sparse.
    if requested >= 10 and len(anchors) * 2 < requested:
        raise GenerationError(
            "INSUFFICIENT_SOURCE_COVERAGE",
            f"Học liệu đã chọn chỉ có {len(anchors)} mệnh đề kiến thức ứng viên cho {requested} câu. "
            "Hãy thêm bài giảng có giải thích quy tắc, quan hệ và ví dụ, hoặc giảm số câu.")


def failed_source_focus_quotes(slots, accepted_slots, rejection_by_slot, catalog) -> list[str]:
    """Rotate evidence only when the failure points to a bad source or Bloom task."""
    rotate_source_codes = {
        "SEMANTIC_CLAIM_INSUFFICIENT", "SEMANTIC_UNSUPPORTED_ANSWER",
        "SEMANTIC_BLOOM_MISMATCH", "HIGH_BLOOM_ANSWER_RESTATES_STEM",
        "SOURCE_HAS_TOPIC_OUTLINE", "EVALUATE_MISSING_DECISION_CRITERIA",
        "SEMANTIC_DUPLICATE_KNOWLEDGE", "DUPLICATE_SOURCE_FRAMING",
    }
    return [catalog[key]["evidence_quote"]
            for slot in slots
            if slot["slot_index"] not in accepted_slots
            and rotate_source_codes & rejection_by_slot.get(slot["slot_index"], {}).keys()
            for key in slot.get("preferred_evidence_ids", []) if key in catalog]


def compute_request_hash(payload_dict: Dict[str, Any]) -> str:
    normalized = json.dumps(payload_dict, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def bound_batch_questions(questions: List[GeneratedQuestion], slot_count: int) -> tuple[List[GeneratedQuestion], int]:
    bounded = questions[:slot_count]
    return bounded, slot_count - len(bounded)


def summarize_provider_timings(events: list[dict]) -> dict[str, float]:
    """Sum allow-listed request metrics without copying provider payloads to a checkpoint."""
    totals = {key: 0.0 for key in (
        "provider_generation_request", "provider_review_request", "quota_wait",
        "generation_prompt_build", "review_prompt_build", "generation_validation",
        "review_validation")}
    for event in events:
        review = event.get("purpose") == "semantic_review"
        mapping = {
            "request_latency_ms": "provider_review_request" if review else "provider_generation_request",
            "quota_wait_ms": "quota_wait",
            "prompt_build_ms": "review_prompt_build" if review else "generation_prompt_build",
            "validation_ms": "review_validation" if review else "generation_validation",
        }
        for source, target in mapping.items():
            value = event.get(source)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
                totals[target] += value
    return {key: round(value, 2) for key, value in totals.items()}


def _record_terminal_timing(job, stage_timings_ms=None, provider_events=None):
    """Merge terminal metadata without discarding accepted-slot checkpoint data."""
    checkpoint = dict(job.checkpoint_json or {})
    timings = dict(checkpoint.get("stage_timings_ms") or {})
    timings.update({key: round(value, 2) for key, value in (stage_timings_ms or {}).items()})
    if job.completed_at is not None:
        timings["end_to_end"] = round(max(0.0,
            (job.completed_at - job.created_at).total_seconds() * 1000), 2)
    checkpoint["stage_timings_ms"] = timings
    if provider_events is not None:
        checkpoint["provider_events"] = provider_events
    job.checkpoint_json = checkpoint


def _mcq_answer_positions(slots, rng=None) -> dict[int, int]:
    """Spread correct-option positions across the planned MCQ slots."""
    mcq_indices = [slot["slot_index"] for slot in slots if slot["question_type"] == "MCQ"]
    positions = [index % 4 for index in range(len(mcq_indices))]
    (rng or random.SystemRandom()).shuffle(positions)
    return dict(zip(mcq_indices, positions))


def _ordered_mcq_options(question: GeneratedQuestion, correct_position: int | None):
    # Keep explicit option references aligned with the stored options.
    letter_reference = re.search(
        r"\b(?:phương\s+án|đáp\s+án|lựa\s+chọn|option|answer)\s*"
        r"(?:(?:đúng|sai|được\s+chọn)\s*)?(?:(?:là|is)\s*)?[:\-]?\s*[\(\[]?\s*[A-D]\b",
        question.explanation, re.IGNORECASE)
    ordinal_reference = re.search(
        r"\b(?:phương\s+án|đáp\s+án|lựa\s+chọn)\s+"
        r"(?:[1-4]|thứ\s+(?:nhất|hai|ba|tư|bốn)|đầu(?:\s+tiên)?|cuối(?:\s+cùng)?)\b"
        r"|\b(?:first|second|third|fourth|last)\s+(?:option|answer)\b",
        question.explanation, re.IGNORECASE)
    if correct_position is None or letter_reference or ordinal_reference:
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
            _record_terminal_timing(job)
        await db.commit()


async def _save_checkpoint(job_id, exam_id, questions, accepted_slots, processed_slots,
                           repair_count, provider_calls, batches, rejection_counts, scores, provider_events=None,
                           question_provenance=None, correct_positions=None, stage_timings_ms=None,
                           source_plan=None, rejection_by_slot=None, candidate_rejections=None,
                           targeted_repair_slots=None):
    """Persist accepted questions and counters in one short transaction."""
    async with get_session_factory()() as db:
        job = await db.get(GenerationJob, job_id)
        if candidate_rejections is not None:
            job.checkpoint_json = {**(job.checkpoint_json or {}),
                                   "candidate_rejections": candidate_rejections,
                                   "targeted_repair_slot_indices": sorted(targeted_repair_slots or [])}
        if job.cancel_requested_at is not None:
            job.status = "CANCELLED"
            job.repair_count = repair_count
            job.attempt_count = provider_calls
            job.completed_at = datetime.now(timezone.utc)
            _record_terminal_timing(job, stage_timings_ms, provider_events)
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
            "rejection_by_slot": {str(index): dict(counts)
                                  for index, counts in (rejection_by_slot or {}).items()},
            "provider_events": provider_events or [],
            "candidate_rejections": candidate_rejections if candidate_rejections is not None else
                                    (job.checkpoint_json or {}).get("candidate_rejections", []),
            "targeted_repair_slot_indices": sorted(targeted_repair_slots or []),
            "question_provenance": question_provenance or [],
            "stage_timings_ms": {key: round(value, 2) for key, value in (stage_timings_ms or {}).items()},
            "semantic_review_enabled": settings.GENERATION_SEMANTIC_REVIEW_ENABLED,
            "source_plan": source_plan or [],
            "source_policy_version": getattr(source_policy, "SOURCE_POLICY_VERSION", "lesson-prose-only"),
            "source_policy_summary": dict(getattr(source_policy, "SOURCE_POLICY_SUMMARY", {})),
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


def _generation_batches(pending, batch_size, *, apivn=False, fast=False):
    groups = ([list(group) for _, group in groupby(pending, key=lambda slot: slot["ability_level"])]
              if apivn else [pending])
    batches = []
    for group in groups:
        limit = batch_size
        if apivn:
            # FAST reviews the wave together; two Evaluate items can share one generation request.
            caps = {"kha": 3, "gioi": 2} if fast else {"kha": 2, "gioi": 1}
            limit = min(limit, caps.get(group[0]["ability_level"], limit))
        batches.extend(group[offset:offset + limit] for offset in range(0, len(group), limit))
    return batches


async def _generate_wave(generator, batch_slots, chunks, language, existing_stems, rejection_by_slot,
                         repair_candidates_by_slot=None, combined_review=False, job_id=None):
    async def run_batch(slots):
        batch_generator = generator
        if len(batch_slots) > 1:
            batch_generator = LLMGenerator(api_key=generator.api_key, use_mock=generator.use_mock)
            batch_generator.exam_profile = generator.exam_profile
            # Planning filled this cache and the batch generators only read its entries.
            batch_generator._catalog_cache = generator._catalog_cache
        repair_options = {"defer_semantic_review": True} if combined_review else {}
        drafts = [repair_candidates_by_slot[slot["slot_index"]] for slot in slots
                  if slot["slot_index"] in (repair_candidates_by_slot or {})]
        if drafts:
            repair_options["repair_candidates"] = drafts
        try:
            output = await batch_generator.generate_questions(
                slots=slots, context_chunks=chunks, language=language,
                existing_stems=list(existing_stems), defer_semantic_repair=True,
                repair_feedback=sanitize_repair_feedback(
                    [{"slot_index": slot["slot_index"], "code": code}
                     for slot in slots for code in rejection_by_slot.get(slot["slot_index"], {})], slots),
                **repair_options)
            return batch_generator, output.questions, None
        except Exception as error:
            return batch_generator, [], error

    results = ([await run_batch(batch_slots[0])] if len(batch_slots) == 1 else
               await asyncio.gather(*(run_batch(slots) for slots in batch_slots)))
    if not combined_review:
        return results
    # Raw candidates never leave this branch without the shared blind/claim gates.
    candidates = [question for _, questions, _ in results for question in questions]
    if not candidates:
        return results
    if job_id is not None:
        async with get_session_factory()() as db:
            job = await db.get(GenerationJob, job_id)
            if job.cancel_requested_at is not None:
                return [(child, [], error) for child, _, error in results]
    from app.services.semantic_verifier import verify_candidates
    reviewer = LLMGenerator(api_key=generator.api_key, use_mock=generator.use_mock)
    review_error = None
    diagnostics = []
    accepted = []
    try:
        accepted, diagnostics = await verify_candidates(
            reviewer, candidates, [slot for batch in batch_slots for slot in batch],
            "apivn", existing_stems=list(existing_stems))
    except Exception as error:
        review_error = (error if isinstance(error, GenerationError) else
                        GenerationError("SEMANTIC_REVIEW_PROVIDER_ERROR", "Không thể kiểm chứng nhóm câu hỏi."))
    first = results[0][0]
    first.last_provider_call_count += reviewer.last_provider_call_count
    first.last_provider_events.extend(reviewer.last_provider_events)
    first.last_semantic_rejections.extend(reviewer.last_semantic_rejections)
    first.last_stop_error = reviewer.last_stop_error or review_error or first.last_stop_error
    verified = {question.slot_index: question for question in accepted}
    reviewed_results = []
    for index, (child, questions, error) in enumerate(results):
        indices = {slot["slot_index"] for slot in batch_slots[index]}
        child.last_diagnostics.extend(item for item in diagnostics
            if item.get("slot_index") in indices or index == 0 and item.get("slot_index") is None)
        reviewed_results.append((child, [verified[slot_index] for slot_index in dict.fromkeys(q.slot_index for q in questions)
            if slot_index in verified], error or (review_error if index == 0 else None)))
    return reviewed_results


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
            run_started_at = datetime.now(timezone.utc)
            run_started_monotonic = time.monotonic()
            queue_wait_ms = max(0.0, (run_started_at - job.created_at).total_seconds() * 1000)
            await db.commit()
            config = job.request_config
            generator.exam_profile = config.get("exam_profile", "BALANCED")
            document_id = job.document_id
            document_ids = generation_document_ids({**config, "document_id": str(document_id)})
            total = int(config["question_count"])
            ability_distribution = ({"trung_binh": 50, "kha": 30, "gioi": 20}
                                    if config.get("generation_mode") == "FAST" else config["ability_distribution"])
            stage_timings_ms = {key: 0.0 for key in (
                "retrieval", "planning", "generation_and_review", "evidence_and_duplicate", "persistence")}
            stage_timings_ms["queue_wait"] = queue_wait_ms
            retrieval_started = time.monotonic()
            try:
                ready_documents = (await db.execute(select(Document).where(
                    Document.id.in_(document_ids), Document.owner_id == owner_id,
                    Document.deleted_at.is_(None), Document.status == "READY",
                ))).scalars().all()
                if len(ready_documents) != len(document_ids) or document_id not in document_ids:
                    raise ContextNotFoundError("Một tài liệu được chọn không còn sẵn sàng hoặc không có quyền truy cập.")
                slots = allocate_questions_by_matrix(total, ability_distribution, config["question_types"])
                for slot in slots:
                    slot["exam_profile"] = config.get("exam_profile", "BALANCED")
                candidate_k = (max(settings.RETRIEVAL_CANDIDATE_K, settings.APIVN_RETRIEVAL_CANDIDATE_K)
                               if settings.GENERATION_PRIMARY_PROVIDER == "apivn"
                               else settings.RETRIEVAL_CANDIDATE_K)
                if len(document_ids) == 1:
                    candidates = await broad_retriever.retrieve_broad_context(
                        document_id=document_ids[0], owner_id=owner_id, db=db,
                        candidate_k=candidate_k)
                else:
                    candidates = await broad_retriever.retrieve_broad_context_many(
                        document_ids=document_ids, owner_id=owner_id, db=db,
                        candidate_k=candidate_k)
                selected, _ = token_budget_manager.select_context_chunks(candidates)
                if not selected:
                    raise ContextNotFoundError("Không có phân đoạn phù hợp với ngân sách token.")
                chunk_ids = [candidate.chunk_id for candidate in selected]
                chunks = (await db.execute(select(DocumentChunk).join(Document).where(
                    DocumentChunk.id.in_(chunk_ids), DocumentChunk.document_id.in_(document_ids),
                    Document.owner_id == owner_id, Document.deleted_at.is_(None), Document.status == "READY",
                ))).scalars().all()
                chunks_map = {chunk.id: chunk for chunk in chunks}
                if len(chunks_map) != len(set(chunk_ids)):
                    raise IndexInconsistentError()
                scores = {candidate.chunk_id: candidate.cosine_similarity for candidate in selected}
                chunks = [chunks_map[candidate.chunk_id] for candidate in selected]
                for candidate, chunk in zip(selected, chunks):
                    if "generation_allowed_ranges" in candidate.metadata:
                        chunk.generation_allowed_ranges = candidate.metadata["generation_allowed_ranges"]
                ensure_source_coverage(generator, chunks, total)
            except Exception as exc:
                logger.error(f"Context preparation failed: {exc}", exc_info=True)
                job.status = "FAILED"
                job.error_code = getattr(exc, "code", "RETRIEVAL_FAILED")
                job.error_message = (str(exc) if getattr(exc, "code", None) == "INSUFFICIENT_SOURCE_COVERAGE"
                                     else "Không thể chuẩn bị ngữ cảnh sinh đề. Vui lòng kiểm tra học liệu/chỉ mục và thử lại.")
                job.completed_at = datetime.now(timezone.utc)
                stage_timings_ms["retrieval"] = (time.monotonic() - retrieval_started) * 1000
                stage_timings_ms["run_wall"] = (time.monotonic() - run_started_monotonic) * 1000
                _record_terminal_timing(job, stage_timings_ms)
                await db.commit()
                return
            stage_timings_ms["retrieval"] = (time.monotonic() - retrieval_started) * 1000
            job.progress_percent = 20
            exam_id = uuid.uuid4()
            db.add(Exam(id=exam_id, owner_id=owner_id, document_id=document_id, job_id=job_id,
                        title=f"Đề thi tự động - {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M')}",
                        total_questions=0, ability_distribution=ability_distribution, review_status="DRAFT"))
            await db.flush()
            db.add_all([ExamDocument(exam_id=exam_id, document_id=value) for value in document_ids])
            await db.commit()

        accepted_slots, processed_slots = set(), set()
        accepted_questions = []
        correct_positions = _mcq_answer_positions(slots)
        existing_stems = []
        used_quotes = []
        failed_focus_quotes = []
        planning_started = time.monotonic()
        slots = generator.plan_source_focus(slots, chunks)
        evidence_catalog = generator._build_evidence_catalog(chunks)
        stage_timings_ms["planning"] = (time.monotonic() - planning_started) * 1000
        source_plan = [{key: slot[key] for key in (
            "slot_index", "question_type", "ability_level", "allowed_bloom_levels",
            "preferred_evidence_ids", "supporting_evidence_ids", "learning_task", "exam_profile") if key in slot}
            for slot in slots]
        rejection_counts = Counter()
        rejection_by_slot = {}
        known_slot_indices = {slot["slot_index"] for slot in slots}

        def note_slot_rejection(code, index):
            if isinstance(index, int) and index in known_slot_indices:
                rejection_by_slot.setdefault(index, Counter())[code] += 1

        repair_count = provider_calls = batches = 0
        provider_events, question_provenance = [], []
        candidate_rejections, targeted_repair_slots = [], set()
        stop_error = None
        cancelled = False

        # APIVN often returns a plausible but ungrounded first candidate for a
        # reasoning slot. Give a large paper two more source-rotating passes,
        # confined to unresolved slots; retain every evidence and answer gate.
        batch_size = (settings.NINEROUTER_BATCH_SIZE
                      if settings.GENERATION_PRIMARY_PROVIDER == "ninerouter" and settings.NINEROUTER_API_KEY else 5)
        wave_size = 1
        apivn_job = (settings.GENERATION_PRIMARY_PROVIDER == "apivn" and bool(settings.APIVN_API_KEY)
                     and custom_generator is None)
        fast_job = (apivn_job and config.get("generation_mode") == "FAST"
                    and settings.GENERATION_SEMANTIC_REVIEW_ENABLED and not generator.use_mock)
        if apivn_job:
            batch_size = settings.APIVN_BATCH_SIZE
            wave_size = settings.APIVN_GENERATION_CONCURRENCY
        round_limit = (7 if total >= 10 else 5) if settings.GENERATION_PRIMARY_PROVIDER == "apivn" else 3
        unproductive_rescue_rounds = 0
        for generation_round in range(round_limit):
            pending = [slot for slot in slots if slot["slot_index"] not in accepted_slots]
            if not pending or stop_error or cancelled:
                break
            final_rescue = generation_round >= 2
            if final_rescue and not accepted_slots:
                break
            accepted_before_round = len(accepted_slots)
            repair_candidates, repaired_plans = {}, {}
            if generation_round:
                if apivn_job:
                    from app.services.generation_fallback import repair_slot_plan
                    latest = {record["slot_index"]: record for record in candidate_rejections}
                    for slot in pending:
                        index = slot["slot_index"]
                        if index in latest and index not in targeted_repair_slots:
                            plan = repair_slot_plan(slot, latest[index], evidence_catalog)
                            if plan is not None:
                                repaired_plans[index] = plan
                                repair_candidates[index] = latest[index]
                fresh = [slot for slot in pending if slot["slot_index"] not in repaired_plans]
                fresh = generator.plan_source_focus(fresh, chunks, used_quotes + failed_focus_quotes) if fresh else []
                plans = {**{slot["slot_index"]: slot for slot in fresh}, **repaired_plans}
                pending = [plans[slot["slot_index"]] for slot in pending]
            current_batch_size = (1 if len(pending) <= 2 else min(2, batch_size)) if final_rescue else batch_size
            round_batches = _generation_batches(pending, current_batch_size, apivn=apivn_job, fast=fast_job)
            for offset in range(0, len(round_batches), wave_size):
                wave_slots = round_batches[offset:offset + wave_size]
                async with get_session_factory()() as db:
                    current = await db.get(GenerationJob, job_id)
                    if current.cancel_requested_at is not None:
                        current.status = "CANCELLED"
                        current.completed_at = datetime.now(timezone.utc)
                        stage_timings_ms["run_wall"] = (time.monotonic() - run_started_monotonic) * 1000
                        _record_terminal_timing(current, stage_timings_ms, provider_events)
                        await db.commit()
                        cancelled = True
                        break
                wave_repairs = {slot["slot_index"]: repair_candidates[slot["slot_index"]]
                                for batch in wave_slots for slot in batch if slot["slot_index"] in repair_candidates}
                targeted_repair_slots.update(wave_repairs)
                generation_started = time.monotonic()
                wave_results = await _generate_wave(
                    generator, wave_slots, chunks, config.get("language", "vi"), existing_stems, rejection_by_slot,
                    repair_candidates_by_slot=wave_repairs, combined_review=fast_job, job_id=job_id)
                stage_timings_ms["generation_and_review"] += (time.monotonic() - generation_started) * 1000
                for batch_generator, _, _ in wave_results:
                    repair_count += getattr(batch_generator, "last_repair_count", 0)
                    provider_calls += getattr(batch_generator, "last_provider_call_count", 0)
                    provider_events.extend(getattr(batch_generator, "last_provider_events", []))
                    for record in getattr(batch_generator, "last_semantic_rejections", []):
                        index, trace_id = record.get("slot_index"), record.get("trace_id")
                        if type(index) is not int or index not in known_slot_indices or not isinstance(trace_id, str):
                            continue
                        candidate_rejections = [prior for prior in candidate_rejections if prior["trace_id"] != trace_id]
                        prior_ids = [prior["trace_id"] for prior in candidate_rejections if prior["slot_index"] == index]
                        if len(prior_ids) >= 2:
                            candidate_rejections = [prior for prior in candidate_rejections if prior["trace_id"] != prior_ids[0]]
                        candidate_rejections.append(record)
                stage_timings_ms.update(summarize_provider_timings(provider_events))

                # A stop error prevents the next wave. Other results in this wave still go through the gates.
                for batch_slots, (batch_generator, batch_questions, error) in zip(wave_slots, wave_results):
                    validation_started = time.monotonic()
                    if error is None:
                        stop_error = stop_error or getattr(batch_generator, "last_stop_error", None)
                    else:
                        code = getattr(error, "code", type(error).__name__)
                        rejection_counts[code] += len(batch_slots)
                        for slot in batch_slots:
                            note_slot_rejection(code, slot["slot_index"])
                        if (isinstance(error, QuotaExhaustedError) or code == "PROVIDER_UNAVAILABLE"
                                or isinstance(code, str) and code.startswith("SEMANTIC_REVIEW_")):
                            stop_error = stop_error or error
                        logger.warning("Generation batch rejected: code=%s slots=%s", code, len(batch_slots))
                    for diagnostic in getattr(batch_generator, "last_diagnostics", []):
                        rejection_counts[diagnostic["code"]] += 1
                        note_slot_rejection(diagnostic["code"], diagnostic.get("slot_index"))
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
                            note_slot_rejection("SLOT_MISMATCH", question.slot_index)
                            continue
                        question.slot_index = slot["slot_index"]
                        del remaining[question.slot_index]
                        verifier.align_quote_offsets(question, chunks_map)
                        valid, _ = verifier.verify_evidence_quote(question, chunks_map)
                        if valid:
                            grounded.append(question)
                        else:
                            rejection_counts["INVALID_EVIDENCE"] += 1
                            note_slot_rejection("INVALID_EVIDENCE", question.slot_index)
                    if remaining:
                        rejection_counts["MISSING_SLOT_OUTPUT"] += len(remaining)
                        for index in remaining:
                            note_slot_rejection("MISSING_SLOT_OUTPUT", index)

                    saved = []
                    if grounded:
                        try:
                            duplicate_flags = await verifier.check_duplicate_questions(grounded, existing_stems)
                        except DuplicateCheckError:
                            rejection_counts["DUPLICATE_CHECK_FAILED"] += len(grounded)
                            for question in grounded:
                                note_slot_rejection("DUPLICATE_CHECK_FAILED", question.slot_index)
                            duplicate_flags = []
                        for question, duplicate in zip(grounded, duplicate_flags):
                            if duplicate:
                                rejection_counts["DUPLICATE_QUESTION"] += 1
                                note_slot_rejection("DUPLICATE_QUESTION", question.slot_index)
                            elif any(source_framing_duplicate(question, prior)
                                     for prior in accepted_questions + saved):
                                rejection_counts["DUPLICATE_SOURCE_FRAMING"] += 1
                                note_slot_rejection("DUPLICATE_SOURCE_FRAMING", question.slot_index)
                            else:
                                saved.append(question)
                                accepted_slots.add(question.slot_index)
                                existing_stems.append(question.stem)
                                used_quotes.extend(source.evidence_quote for source in question.sources)
                    accepted_questions.extend(saved)
                    stage_timings_ms["evidence_and_duplicate"] += (time.monotonic() - validation_started) * 1000
                    persistence_started = time.monotonic()
                    checkpoint_ok = await _save_checkpoint(
                        job_id, exam_id, saved, accepted_slots, processed_slots, repair_count,
                        provider_calls, batches, rejection_counts, scores, provider_events,
                        question_provenance + [item for item in getattr(batch_generator, "last_question_provenance", [])
                                               if item["slot_index"] in {q.slot_index for q in saved}],
                        correct_positions, stage_timings_ms=stage_timings_ms, source_plan=source_plan,
                        rejection_by_slot=rejection_by_slot, candidate_rejections=candidate_rejections,
                        targeted_repair_slots=targeted_repair_slots)
                    stage_timings_ms["persistence"] += (time.monotonic() - persistence_started) * 1000
                    question_provenance.extend(item for item in getattr(batch_generator, "last_question_provenance", [])
                                               if item["slot_index"] in {q.slot_index for q in saved})
                    if not checkpoint_ok:
                        cancelled = True
                        break
                if stop_error or cancelled:
                    break

            # A source/Bloom failure needs a different fact in the next round.
            # A wrong answer with sound evidence instead needs a corrected
            # answer on the same fact, so do not rotate for that case.
            failed_focus_quotes.extend(failed_source_focus_quotes(
                pending, accepted_slots, rejection_by_slot, evidence_catalog))
            if final_rescue:
                unproductive_rescue_rounds = (0 if len(accepted_slots) > accepted_before_round
                                              else unproductive_rescue_rounds + 1)
                if unproductive_rescue_rounds >= 3:
                    logger.info("Generation rescue stopped after three rounds without a valid question")
                    break

        async with get_session_factory()() as db:
            job = await db.get(GenerationJob, job_id)
            stage_timings_ms["run_wall"] = (time.monotonic() - run_started_monotonic) * 1000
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
                    missing_abilities = Counter(slot["ability_level"] for slot in slots
                                                if slot["slot_index"] not in accepted_slots)
                    ability_names = {"trung_binh": "Trung bình", "kha": "Khá", "gioi": "Giỏi"}
                    missing_summary = ", ".join(
                        f"{ability_names[level]} {missing_abilities[level]}"
                        for level in ("trung_binh", "kha", "gioi") if missing_abilities[level])
                    job.error_message = (
                        f"Đã lưu {job.valid_count}/{total} câu hợp lệ; còn thiếu {missing_summary}. "
                        "Các câu này chưa vượt qua kiểm chứng. Hãy chọn thêm học liệu có phần giảng giải, "
                        "quy tắc và ví dụ phù hợp, hoặc giảm số câu/mức năng lực yêu cầu."
                    )
                    if job.error_code == "SEMANTIC_REVIEW_PROVIDER_ERROR":
                        job.error_message = (
                            f"Đã lưu {job.valid_count}/{total} câu hợp lệ. "
                            "Dịch vụ kiểm chứng trả lỗi và tác vụ đã dừng."
                        )
                    if any(code in rejection_counts for code in (
                            "SEMANTIC_BLOOM_MISMATCH", "SEMANTIC_UNSUPPORTED_ANSWER", "SEMANTIC_WRONG_ANSWER")):
                        job.error_message += " Một số câu chưa được chứng minh đúng đáp án hoặc đúng mức Bloom từ học liệu đã chọn; hãy kiểm tra phần giảng giải và cấu hình."

                job.completed_at = datetime.now(timezone.utc)
            _record_terminal_timing(job, stage_timings_ms, provider_events)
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
                _record_terminal_timing(job)
                await db.commit()
        except Exception as persistence_error:
            logger.error("Cannot persist failed generation state: job=%s code=%s",
                         job_id, type(persistence_error).__name__)
