"""Recheck a completed evidence exam once without generating or changing an exam.

Run with backend/.venv Python from the project root:
    python scripts/qa_semantic_recheck.py --exam-dir <per-run> --output <new-dir>

The chosen provider uses its existing configuration and credentials. There is
no provider fallback, credential change, raw prompt capture, or database write.
Refuse a live review while any main-database generation job is active.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
import sys
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
TERMINAL = {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}
CONFIG_KEYS = {"document_id", "question_count", "ability_distribution", "question_types", "exam_profile", "language"}
SAFE_EVENT_FIELDS = {"provider", "model", "purpose", "http_status", "slot_indices",
                     "request_latency_ms", "quota_wait_ms", "error_code", "prompt_tokens",
                     "completion_tokens", "total_tokens", "actual_bloom_summary"}


def emit(event, **data):
    print(json.dumps({"event": event, **data}, ensure_ascii=True), flush=True)


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_diagnostics(diagnostics):
    result = []
    for item in diagnostics:
        code = item.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z_]{3,100}", code):
            continue
        row = {"code": code}
        for key in ("slot_index", "candidate_id"):
            if type(item.get(key)) is int:
                row[key] = item[key]
        result.append(row)
    return result


def safe_bloom_summary(value):
    levels = {"Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create", "UNKNOWN"}
    if not isinstance(value, dict):
        return {}
    result = {}
    for group in ("accepted", "rejected"):
        counts = value.get(group)
        result[group] = {level: count for level, count in counts.items()
                         if level in levels and type(count) is int and count >= 0} if isinstance(counts, dict) else {}
    number = value.get("unclassified_rejected")
    if type(number) is int and number >= 0:
        result["unclassified_rejected"] = number
    return result


def load_candidates(exam_dir):
    """Dense exam order is the sorted retained original slot order."""
    from app.schemas.job import CreateGenerationJobRequest
    from app.schemas.question import GeneratedQuestion, allocate_questions_by_matrix

    exam_path, job_path = exam_dir / "exam.json", exam_dir / "job.json"
    exam = json.loads(exam_path.read_text(encoding="utf-8"))
    job = json.loads(job_path.read_text(encoding="utf-8"))
    if job.get("status") not in TERMINAL:
        raise ValueError("EVIDENCE_JOB_NOT_TERMINAL")
    raw_config = job.get("request_config")
    if not isinstance(raw_config, dict) or set(raw_config) - CONFIG_KEYS:
        raise ValueError("UNSUPPORTED_EVIDENCE_CONFIG")
    config = CreateGenerationJobRequest.model_validate(raw_config).model_dump(mode="json")
    if (str(exam.get("job_id")) != str(job.get("job_id"))
            or str(exam.get("document_id")) != config["document_id"]):
        raise ValueError("EXAM_JOB_CONFIG_MISMATCH")
    questions = sorted(exam.get("questions", []), key=lambda item: item["order_index"])
    if not questions:
        raise ValueError("NO_QUESTIONS_TO_RECHECK")
    if (len(questions) != job.get("valid_count")
            or [q["order_index"] for q in questions] != list(range(1, len(questions) + 1))):
        raise ValueError("EVIDENCE_COUNT_OR_ORDER_MISMATCH")
    retained = job.get("checkpoint", {}).get("accepted_slot_indices")
    if (not isinstance(retained, list) or any(type(index) is not int for index in retained)
            or retained != sorted(set(retained)) or len(retained) != len(questions)):
        raise ValueError("ORIGINAL_SLOT_MAPPING_UNAVAILABLE")
    slots = allocate_questions_by_matrix(config["question_count"], config["ability_distribution"], config["question_types"])
    slot_map = {slot["slot_index"]: slot for slot in slots}
    for slot in slots:
        slot["exam_profile"] = config["exam_profile"]
    chunks_path = exam_dir.parent / ("qa-source-chunks-" + config["document_id"] + ".json")
    if not chunks_path.is_file():
        chunks_path = exam_dir.parent / "source-chunks.json"
    if not chunks_path.is_file():
        raise ValueError("SOURCE_CHUNK_EVIDENCE_UNAVAILABLE")
    chunks = {row["id"]: row for row in json.loads(chunks_path.read_text(encoding="utf-8"))}
    candidates, mapping = [], []
    seen_ids = set()
    for question, slot_index in zip(questions, retained):
        slot = slot_map.get(slot_index)
        if (slot is None or question["question_type"] != slot["question_type"]
                or question["ability_level"] != slot["ability_level"]):
            raise ValueError("RETAINED_QUESTION_SLOT_MISMATCH")
        question_id = str(uuid.UUID(question["id"]))
        if question_id in seen_ids:
            raise ValueError("DUPLICATE_EVIDENCE_QUESTION_ID")
        seen_ids.add(question_id)
        answers = question["answers"]
        kind = question["question_type"]
        if kind == "MCQ":
            answers = sorted(answers, key=lambda answer: answer["option_order"])
            if (len(answers) != 4 or [a["option_order"] for a in answers] != [1, 2, 3, 4]
                    or any(type(a["is_correct"]) is not bool for a in answers)
                    or sum(a["is_correct"] for a in answers) != 1):
                raise ValueError("INVALID_SAVED_MCQ_ANSWERS")
            correct = next(answer for answer in answers if answer["is_correct"])
            options = [{"text": answer["answer_text"], "is_correct": answer["is_correct"]} for answer in answers]
        else:
            if len(answers) != 1:
                raise ValueError("INVALID_SAVED_NON_MCQ_ANSWERS")
            correct, options = answers[0], []
        sources = []
        for source in question["sources"]:
            chunk = chunks.get(source["chunk_id"])
            start, end = source["evidence_start"], source["evidence_end"]
            if (chunk is None or type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= len(chunk["content"])
                    or chunk["content"][start:end] != source["evidence_quote"]):
                raise ValueError("SAVED_SOURCE_OFFSETS_MISMATCH")
            sources.append({key: source[key] for key in ("chunk_id", "evidence_quote", "evidence_start", "evidence_end")})
        candidate = GeneratedQuestion.model_validate({
            "slot_index": slot_index, "question_type": kind, "ability_level": question["ability_level"],
            "bloom_level": question["bloom_level"], "stem": question["stem"], "options": options,
            "answer_text": correct["answer_text"], "explanation": correct.get("explanation"),
            "rubric": correct.get("rubric_json") or [], "sources": sources})
        candidates.append(candidate)
        mapping.append({"candidate_id": len(candidates), "question_id": question_id,
                        "order_index": question["order_index"], "slot_index": slot_index,
                        "original_bloom": question["bloom_level"]})
    return config, candidates, slots, mapping, {
        "exam_id": str(exam["id"]), "job_id": str(job["job_id"]), "question_count": len(candidates),
        "exam_sha256": file_hash(exam_path), "job_sha256": file_hash(job_path),
        "source_chunks_sha256": file_hash(chunks_path), "exact_saved_sources_verified": True,
        "source_policy_version": job.get("checkpoint", {}).get("source_policy_version"),
        "source_policy_summary": job.get("checkpoint", {}).get("source_policy_summary")}


def manual_comparison(exam_dir, mapping, accepted_ids):
    path = exam_dir / "manual-review.json"
    if not path.is_file():
        return {"status": "NOT_PROVIDED", "academic_approval": False}
    data = json.loads(path.read_text(encoding="utf-8"))
    by_order = {row["order_index"]: row["question_id"] for row in mapping}
    input_ids = {row["question_id"] for row in mapping}
    labels = {}
    for row in data.get("questions", []):
        question_id = row.get("question_id") or by_order.get(row.get("order_index"))
        label = row.get("question_usable")
        if question_id not in input_ids or type(label) is not bool:
            continue
        if question_id in labels:
            raise ValueError("DUPLICATE_MANUAL_REVIEW_LABEL")
        labels[question_id] = label
    accepted = set(accepted_ids)
    tp = sorted(question_id for question_id, usable in labels.items() if usable and question_id in accepted)
    fp = sorted(question_id for question_id, usable in labels.items() if not usable and question_id in accepted)
    fn = sorted(question_id for question_id, usable in labels.items() if usable and question_id not in accepted)
    tn = sorted(question_id for question_id, usable in labels.items() if not usable and question_id not in accepted)
    return {"status": "TECHNICAL_REVIEW_COMPARISON", "academic_approval": False,
            "manual_review_sha256": file_hash(path), "label_field": "question_usable",
            "labelled_count": len(labels), "unlabelled_question_ids": sorted(input_ids - set(labels)),
            "true_accept_count": len(tp), "false_accept_count": len(fp),
            "false_reject_count": len(fn), "true_reject_count": len(tn),
            "true_accept_question_ids": tp, "false_accept_question_ids": fp,
            "false_reject_question_ids": fn, "true_reject_question_ids": tn,
            "limitation": "Agreement with one independent technical review; not faculty approval or an accuracy benchmark."}


async def execute(args):
    from sqlalchemy import select, func
    from app.core.config import settings
    from app.core.database import get_session_factory
    from app.models import GenerationJob
    from app.services.llm_generator import LLMGenerator
    from app.services.semantic_verifier import verify_candidates, REVIEW_INSTRUCTION

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    result = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "provider": args.provider,
              "review_calls_requested": 1, "automatic_fallback": False, "academic_approval": False,
              "database_writes": False, "credentials_modified": False,
              "review_instruction_sha256": hashlib.sha256(REVIEW_INSTRUCTION.encode("utf-8")).hexdigest(),
              "review_module_sha256": file_hash(ROOT / "backend" / "app" / "services" / "semantic_verifier.py")}
    generator = None
    stage = "load_evidence"
    try:
        exam_dir = Path(args.exam_dir).resolve()
        config, candidates, slots, mapping, source = load_candidates(exam_dir)
        result["input"] = source
        result["request_config"] = config
        result["question_mapping"] = mapping
        # Parse optional labels before spending tokens; labels never enter model input.
        manual_comparison(exam_dir, mapping, [])
        model = {"ninerouter": settings.NINEROUTER_GENERATION_MODEL,
                 "gemini": settings.GEMINI_GENERATION_MODEL, "groq": settings.GROQ_GENERATION_MODEL}[args.provider]
        result["model"] = model
        if args.provider == "ninerouter" and model != "kr/claude-sonnet-4.5":
            raise ValueError("UNAPPROVED_NINEROUTER_ROUTE")
        if args.provider == "groq" and model not in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}:
            raise ValueError("UNAPPROVED_GROQ_MODEL")
        if args.provider == "gemini" and model != "gemini-3.5-flash-lite":
            raise ValueError("UNAPPROVED_GEMINI_MODEL")
        stage = "active_job_check"
        async with get_session_factory()() as db:
            count = (await db.execute(select(func.count(GenerationJob.id)).where(
                GenerationJob.status.in_(["QUEUED", "RUNNING"])))).scalar_one()
        result["active_generation_jobs_before_call"] = count
        if count:
            raise ValueError("GENERATION_JOBS_ACTIVE_REFUSING_REVIEW")
        dump(output / "result.json", result)
        emit("recheck_prepared", evidence_dir=str(output), question_count=len(candidates),
             provider=args.provider, model=model, active_generation_jobs=0)
        generator = LLMGenerator(use_mock=False)
        stage = "semantic_review"
        started = time.monotonic()
        accepted, diagnostics = await verify_candidates(generator, candidates, slots, args.provider, existing_stems=[])
        result["review_wall_seconds"] = round(time.monotonic() - started, 3)
        by_slot = {row["slot_index"]: row for row in mapping}
        result["accepted"] = [{**by_slot[question.slot_index], "reviewed_bloom": question.bloom_level}
                              for question in accepted]
        result["accepted_question_ids"] = [row["question_id"] for row in result["accepted"]]
        result["accepted_slot_indices"] = [row["slot_index"] for row in result["accepted"]]
        result["accepted_count"] = len(accepted)
        result["rejected_count"] = len(candidates) - len(accepted)
        result["diagnostics"] = safe_diagnostics(diagnostics)
        result["rejection_counts"] = dict(Counter(row["code"] for row in result["diagnostics"]
                                                  if row["code"] != "SEMANTIC_BLOOM_RELABELLED"))
        result["manual_comparison"] = manual_comparison(exam_dir, mapping, result["accepted_question_ids"])
        result["status"] = "COMPLETE"
    except Exception as error:
        failure = {"stage": stage, "type": type(error).__name__,
                   "frames": [{"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                              for frame in traceback.extract_tb(error.__traceback__)]}
        code = getattr(error, "code", None)
        if isinstance(code, str) and re.fullmatch(r"[A-Z_]{3,100}", code):
            failure["code"] = code
        elif re.fullmatch(r"[A-Z_]{3,100}", str(error)):
            failure["code"] = str(error)
        result["failure"], result["status"] = failure, "FAILED"
    finally:
        events = generator.last_provider_events if generator else []
        result["provider_events"] = [{key: value for key, value in event.items() if key in SAFE_EVENT_FIELDS}
                                      | ({"validation_rejections": safe_diagnostics(event["validation_rejections"])}
                                         if "validation_rejections" in event else {}) for event in events]
        for event in result["provider_events"]:
            if "actual_bloom_summary" in event:
                event["actual_bloom_summary"] = safe_bloom_summary(event["actual_bloom_summary"])
        result["provider_call_count"] = generator.last_provider_call_count if generator else 0
        result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        dump(output / "result.json", result)
    emit("recheck_complete", evidence_dir=str(output), status=result["status"],
         accepted_count=result.get("accepted_count"), provider_call_count=result["provider_call_count"],
         manual_comparison=result.get("manual_comparison"))
    return 0 if result["status"] == "COMPLETE" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exam-dir", required=True, help="Completed per-run directory containing exam.json and job.json")
    parser.add_argument("--output", required=True, help="New evidence directory; never overwrite existing evidence")
    parser.add_argument("--provider", choices=("ninerouter", "gemini", "groq"), default="ninerouter")
    args = parser.parse_args()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        return asyncio.run(execute(args))
    except Exception as error:
        emit("recheck_failed", stage="prepare", failure_type=type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
