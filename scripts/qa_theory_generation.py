"""Snapshot and replay source-backed generation cases in isolated QA data.

Use backend/.venv Python from the project root. --snapshot-only reads baseline
jobs, exams, and chunks and writes local evidence; it never calls a model.
--run creates a fresh QA teacher, uploads the same source bytes through the UI,
and replays the sanitized configs. All generated exams remain DRAFT.

QA_PLAYWRIGHT_PATH and QA_CHROME_PATH can select an existing local installation.
Credentials, auth responses, browser storage, HAR, and traces are never saved.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import secrets
import sys
import time
import traceback
import unicodedata
from urllib.parse import urlparse
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
SOURCE_DOCUMENT = "eb2b312b-c0af-44b7-93d8-0a53fbd9fbb9"
DEFAULT_JOBS = (
    ("theory-mixed", "fccdbb5a-5eba-498b-8292-82836e6ca3fb"),
    ("balanced-mcq", "13aeaad9-8815-4db6-a7b5-94107937fa68"),
)
TERMINAL = {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}
CONFIG_KEYS = {"document_id", "document_ids", "question_count", "ability_distribution", "question_types", "exam_profile", "language"}
CHECKPOINT_KEYS = {
    "exam_id", "accepted_slot_indices", "completed_batches", "valid_questions",
    "rejection_counts", "provider_events", "question_provenance", "stage_timings",
    "stage_timings_ms", "stage_timings_seconds", "timings", "timing_seconds", "generation_diagnostics",
    "source_plan", "semantic_review_enabled", "source_policy_version", "source_policy_summary",
}
EVENT_KEYS = {
    "provider", "model", "http_status", "request_latency_ms", "quota_wait_ms",
    "total_tokens", "input_tokens", "output_tokens", "prompt_tokens", "completion_tokens",
    "slot_indices", "pending_slot_indices", "requested_slots", "phase", "repair",
    "error_code", "finish_reason", "attempt", "round", "generation_round",
    "purpose", "candidates_per_slot", "validation_rejections",
    "actual_bloom_summary",
}


def emit(event, **data):
    print(json.dumps({"event": event, **data}, ensure_ascii=True), flush=True)


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def normalized(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold()))


def safe_checkpoint(value):
    result = {key: value[key] for key in CHECKPOINT_KEYS if key in value}
    if "provider_events" in result:
        result["provider_events"] = [{key: event[key] for key in EVENT_KEYS if key in event}
                                     for event in result["provider_events"] if isinstance(event, dict)]
        for event in result["provider_events"]:
            if "actual_bloom_summary" in event:
                event["actual_bloom_summary"] = safe_bloom_summary(event["actual_bloom_summary"])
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


def sanitize_config(value):
    from app.schemas.job import CreateGenerationJobRequest
    if not isinstance(value, dict) or set(value) - CONFIG_KEYS:
        raise ValueError("UNSUPPORTED_CASE_CONFIG")
    value = {key: item for key, item in value.items() if item is not None}
    # Stored canonical configs also retain the primary legacy field. The public
    # request has exactly one source field; normalize storage to that wire form.
    if "document_ids" in value and "document_id" in value:
        if not value["document_ids"] or str(value["document_id"]) != str(sorted(value["document_ids"], key=str)[0]):
            raise ValueError("CANONICAL_SOURCE_CONFIG_MISMATCH")
        value = {key: item for key, item in value.items() if key != "document_id"}
    # This browser exposes sliders in increments of five and Vietnamese text.
    config = CreateGenerationJobRequest.model_validate(value).model_dump(mode="json", exclude_none=True)
    if "document_ids" in config and len(config["document_ids"]) == 1:
        config["document_id"] = config.pop("document_ids")[0]
    dist = config["ability_distribution"]
    if (set(dist) != {"trung_binh", "kha", "gioi"}
            or any(not isinstance(v, int) or v < 0 or v > 100 or v % 5 for v in dist.values())
            or config["language"] != "vi"):
        raise ValueError("CASE_NOT_REPRESENTABLE_BY_UI")
    return config


def chunk_rows(chunks):
    fields = ("id", "document_id", "chunk_index", "content", "token_count", "token_count_is_estimate",
              "page_start", "page_end", "char_start", "char_end", "content_sha256",
              "vector_id", "embedding_model", "embedding_dimension")
    return [{key: str(getattr(chunk, key)) if key in {"id", "document_id"} else getattr(chunk, key)
             for key in fields} for chunk in chunks]


def chunk_fingerprint(rows):
    # IDs change on re-upload; offsets, contents and the embedding contract must not.
    fields = ("chunk_index", "content", "char_start", "char_end", "page_start", "page_end",
              "content_sha256", "embedding_model", "embedding_dimension")
    return hashlib.sha256(json.dumps([{key: row[key] for key in fields} for row in rows],
                                    sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def source_policy_evidence(chunks):
    from app.services.rag import source_policy
    policy = source_policy.analyze_sources(chunks)
    groups = {}
    for chunk in chunks:
        groups.setdefault(str(getattr(chunk, "document_id", "legacy")), []).append(chunk)
    documents, units = {}, []
    for document_id, document_chunks in groups.items():
        intervals = sorted((chunk.char_start + a, chunk.char_start + b)
                           for chunk in document_chunks for a, b in policy[chunk.id]["generation_allowed_ranges"])
        merged = []
        for start, end in intervals:
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        text = [" "] * max((chunk.char_start + len(chunk.content) for chunk in document_chunks), default=0)
        for chunk in document_chunks:
            text[chunk.char_start:chunk.char_start + len(chunk.content)] = chunk.content
        text = "".join(text)
        units.extend(unit.strip() for a, b in merged for unit in re.split(r"[.!?\n]+", text[a:b])
                     if len(re.findall(r"\w+", unit)) >= 8)
        documents[document_id] = {"allowed_document_ranges": merged,
                                  "allowed_unique_characters": sum(b - a for a, b in merged)}
    predicate = re.compile(r"\b(?:là|bao gồm|phản ánh|giúp|được|có|phải|cần|cho phép|nhằm|đòi hỏi|"
                           r"xác định|mô tả|thể hiện|dẫn đến|tạo ra|quy định)\b", re.I)
    propositions = [unit for unit in units if predicate.search(unit) and not unit.isupper()]
    return {"source_policy_version": getattr(source_policy, "SOURCE_POLICY_VERSION", "legacy-unversioned"),
            "source_policy_summary": getattr(source_policy, "SOURCE_POLICY_SUMMARY", None),
            "policy_evaluation_scope": "Current local QA policy; the job checkpoint identifies the backend-loaded policy separately",
            "chunks": {str(key): value for key, value in policy.items()},
            "documents": documents,
            "allowed_document_ranges": next(iter(documents.values()))["allowed_document_ranges"] if len(documents) == 1 else None,
            "allowed_unique_characters": sum(item["allowed_unique_characters"] for item in documents.values()),
            "long_sentence_or_line_count": len(units),
            "proposition_count_heuristic": len(propositions), "proposition_candidates": propositions,
            "heuristic_note": "Eight-or-more-word Vietnamese units with a simple predicate marker, excluding uppercase headings. "
                              "Informational only: not a validated count of teachable facts or an acceptance cap."}


def save_blind_review(directory, exam):
    """The reviewer infers an answer/Bloom before seeing stored answer/labels."""
    questions = list(exam.get("questions", []))
    random.SystemRandom().shuffle(questions)
    packet, key, template = [], [], []
    for question in questions:
        blind_id = uuid.uuid4().hex[:12]
        packet.append({"blind_id": blind_id, "question_type": question["question_type"],
                       "stem": question["stem"],
                       "options": [{"option_order": a["option_order"], "text": a["answer_text"]}
                                   for a in question["answers"]] if question["question_type"] == "MCQ" else [],
                       "evidence": [s["evidence_quote"] for s in question["sources"]]})
        key.append({"blind_id": blind_id, "question_id": question["id"],
                    "order_index": question["order_index"], "ability_level": question["ability_level"],
                    "bloom_level": question["bloom_level"], "stored_answers": question["answers"]})
        template.append({"blind_id": blind_id, "independent_answer": None,
                         "independent_bloom": None, "source_entailment": None,
                         "answer_unique": None, "closed_book_sufficient": None,
                         "plausible_distractors": None, "semantic_duplicate_of": [],
                         "verdict": "PENDING", "reason_vi": None})
    dump(directory / "blind-review-packet.json", {"questions": packet})
    dump(directory / "blind-review-key.json", {"questions": key})
    dump(directory / "manual-review-template.json", {
        "review_status": "PENDING", "academic_approval": False,
        "instructions": "Review blind packet first. Infer answer and cognitive operation before opening key. "
                        "Then reconcile stored answer/Bloom. Technical checks do not imply semantic quality.",
        "questions": template})


async def read_exam(db, job_id):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models import Exam, Question
    from app.schemas.exam import ExamDetailResponse
    exam = (await db.execute(select(Exam).where(Exam.job_id == job_id).options(
        selectinload(Exam.questions).selectinload(Question.answers),
        selectinload(Exam.questions).selectinload(Question.sources)))).scalar_one_or_none()
    return ExamDetailResponse.model_validate(exam).model_dump(mode="json") if exam else None


def job_evidence(job):
    checkpoint = safe_checkpoint(job.checkpoint_json or {})
    events = checkpoint.get("provider_events", [])
    return {"job_id": str(job.id), "document_id": str(job.document_id), "status": job.status,
            "requested_count": job.requested_count, "valid_count": job.valid_count,
            "failed_count": job.failed_count, "error_code": job.error_code,
            "provider_model": job.provider_model, "provider_call_count": job.attempt_count,
            "repair_count": job.repair_count, "created_at": job.created_at,
            "completed_at": job.completed_at, "request_config": sanitize_config(job.request_config),
            "checkpoint": checkpoint,
            "metrics": {"provider_request_seconds": round(sum(e.get("request_latency_ms", 0) or 0 for e in events) / 1000, 3),
                        "quota_wait_seconds": round(sum(e.get("quota_wait_ms", 0) or 0 for e in events) / 1000, 3),
                        "generation_tokens": sum(e.get("total_tokens", 0) or 0 for e in events),
                        "provider_http_statuses": dict(Counter(str(e.get("http_status")) for e in events))}}


class TheoryProbe:
    def __init__(self, args):
        self.args = args
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
        self.out = Path(args.output).resolve() if args.output else ROOT / "Document" / "evidence" / ("theory-generation-" + self.run_id)
        self.out.mkdir(parents=True, exist_ok=False)
        self.result = {"run_id": self.run_id, "started_at_utc": datetime.now(timezone.utc).isoformat(),
                       "mode": "configure-only" if args.configure_only else "run" if args.run else "snapshot-only",
                       "repeats": args.repeats,
                       "runs": [], "errors": [], "manual_quality_review_required": True,
                       "academic_approval": False, "runtime": {"python": platform.python_version()},
                       "cache_policy": "Existing embedding caches retained; isolated QA source reused across cases/repeats"}
        self.page = self.current = self.latest_job = None
        self.stage = "snapshot"
        self.cases = []

    def save(self):
        dump(self.out / "result.json", self.result)
        if self.current is not None:
            dump(self.run_dir / "result.json", self.current)

    async def snapshot(self):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.models import Document, DocumentChunk, GenerationJob
        from app.core.config import settings
        self.result["configuration"] = {
            "primary_provider": settings.GENERATION_PRIMARY_PROVIDER,
            "ninerouter_model": settings.NINEROUTER_GENERATION_MODEL,
            "gemini_model": settings.GEMINI_GENERATION_MODEL,
            "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
            "semantic_review_enabled": getattr(settings, "GENERATION_SEMANTIC_REVIEW_ENABLED", None),
            "batch_size": settings.NINEROUTER_BATCH_SIZE,
            "pacing_enabled": settings.GENERATION_QUOTA_PACING_ENABLED,
        }
        requested = None
        if self.args.case_json:
            value = json.loads(Path(self.args.case_json).read_text(encoding="utf-8"))
            if isinstance(value, dict) and set(value) == {"cases"}:
                value = value["cases"]
            if not isinstance(value, list) or not value:
                raise ValueError("CASE_JSON_MUST_BE_NONEMPTY_LIST")
            requested = []
            for item in value:
                if not isinstance(item, dict) or set(item) - {"case_name", "baseline_job_id", "config"}:
                    raise ValueError("UNSUPPORTED_CASE_FIELDS")
                requested.append((item.get("case_name", "case-" + str(len(requested) + 1)),
                                  item.get("baseline_job_id"), sanitize_config(item["config"])))
        else:
            requested = [(name, job_id, None) for name, job_id in DEFAULT_JOBS]
        baselines = self.out / "baseline"
        baselines.mkdir()
        source_id = None
        async with get_session_factory()() as db:
            # Baseline extraction performs SELECT only; no account or source mutations.
            for index, (name, baseline_id, config) in enumerate(requested, 1):
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name):
                    raise ValueError("INVALID_CASE_NAME")
                baseline = await db.get(GenerationJob, uuid.UUID(baseline_id)) if baseline_id else None
                if baseline_id and baseline is None:
                    raise ValueError("BASELINE_JOB_NOT_FOUND")
                config = config or sanitize_config(baseline.request_config)
                if baseline and config != sanitize_config(baseline.request_config):
                    raise ValueError("BASELINE_CONFIG_MISMATCH")
                if source_id and source_id != config["document_id"]:
                    raise ValueError("CASES_MUST_USE_SAME_SOURCE")
                source_id = config["document_id"]
                directory = baselines / f"{index:02d}-{name}"
                directory.mkdir()
                case = {"case_name": name, "baseline_job_id": baseline_id, "config": config}
                self.cases.append(case)
                dump(directory / "config.json", case)
                if baseline:
                    dump(directory / "job.json", job_evidence(baseline))
                    exam = await read_exam(db, baseline.id)
                    if exam:
                        dump(directory / "exam.json", exam)
                        save_blind_review(directory, exam)
                    if baseline.status not in TERMINAL:
                        raise ValueError("BASELINE_JOB_NOT_TERMINAL")
            self.source = await db.get(Document, uuid.UUID(source_id))
            if self.source is None or self.source.deleted_at or self.source.status != "READY":
                raise ValueError("SOURCE_NOT_READY")
            chunks = (await db.execute(select(DocumentChunk).where(
                DocumentChunk.document_id == self.source.id).order_by(DocumentChunk.chunk_index))).scalars().all()
            for case in self.cases:
                if case["baseline_job_id"]:
                    baseline = await db.get(GenerationJob, uuid.UUID(case["baseline_job_id"]))
                    if baseline.owner_id != self.source.owner_id or baseline.document_id != self.source.id:
                        raise ValueError("BASELINE_SOURCE_OWNER_MISMATCH")
            self.source_chunks = chunk_rows(chunks)
            policy = source_policy_evidence(chunks)
        self.source_path = Path(self.source.file_path)
        if not self.source_path.is_absolute():
            self.source_path = ROOT / "backend" / self.source_path
        if not self.source_path.is_file():
            raise ValueError("SOURCE_FILE_UNAVAILABLE")
        actual_hash = hashlib.sha256(self.source_path.read_bytes()).hexdigest()
        if actual_hash != self.source.content_sha256:
            raise ValueError("SOURCE_FILE_HASH_MISMATCH")
        dump(baselines / "source-chunks.json", self.source_chunks)
        dump(baselines / "source-policy.json", policy)
        dump(self.out / "cases.json", self.cases)
        self.result["source"] = {"document_id": str(self.source.id), "title": self.source.title,
                                 "file_type": self.source.file_type, "file_size_bytes": self.source.file_size_bytes,
                                 "content_sha256": actual_hash, "chunk_count": len(self.source_chunks),
                                 "chunk_fingerprint": chunk_fingerprint(self.source_chunks),
                                 "allowed_unique_characters": policy["allowed_unique_characters"],
                                 "proposition_count_heuristic": policy["proposition_count_heuristic"]}
        self.result["baseline_saved"] = True
        self.save()
        emit("snapshot_complete", evidence_dir=str(self.out), case_count=len(self.cases),
             source_chunk_count=len(self.source_chunks))

    async def shot(self, path):
        await self.page.screenshot(path=str(path), full_page=True,
                                   mask=[self.page.locator('input[type="password"]')])

    async def on_response(self, response):
        path = urlparse(response.url).path
        if not path.startswith("/api/v1/"):
            return
        if response.status >= 400:
            self.result["errors"].append({"kind": "api", "path": path,
                                          "method": response.request.method, "status": response.status})
        if (self.current and response.status == 200 and response.request.method == "GET"
                and path == "/api/v1/generation-jobs/" + self.current.get("job_id", "")):
            try:
                self.latest_job = await response.json()
            except Exception:
                self.current["poll_parse_failure"] = True

    async def ensure_idle(self):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.models import GenerationJob
        async with get_session_factory()() as db:
            active = (await db.execute(select(GenerationJob.id).where(
                GenerationJob.status.in_(["QUEUED", "RUNNING"])).limit(1))).scalar_one_or_none()
            if active is not None:
                raise RuntimeError("EXISTING_GENERATION_JOB_ACTIVE")

    async def setup(self, browser):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.core.security import hash_password
        from app.models import User, DocumentChunk
        self.stage = "qa_setup"
        await self.ensure_idle()
        email = "qa-theory-" + self.run_id.lower() + "@example.com"
        password = secrets.token_urlsafe(24)
        async with get_session_factory()() as db:
            teacher = User(id=uuid.uuid4(), email=email, password_hash=hash_password(password),
                           full_name="QA Theory " + self.run_id, role="teacher", must_change_password=False)
            db.add(teacher)
            await db.commit()
            self.qa_teacher_id = teacher.id
        self.result["qa_teacher_id"] = str(self.qa_teacher_id)
        context = await browser.new_context(viewport={"width": 1440, "height": 1000},
                                            timezone_id="Asia/Ho_Chi_Minh")
        self.page = await context.new_page()
        self.page.set_default_timeout(20000)
        self.page.on("response", self.on_response)
        self.page.on("pageerror", lambda error: self.result["errors"].append(
            {"kind": "page", "type": type(error).__name__}))
        self.page.on("console", lambda message: self.result["errors"].append(
            {"kind": "console", "type": "error"}) if message.type == "error" else None)
        self.page.on("requestfailed", lambda request: self.result["errors"].append(
            {"kind": "request", "path": urlparse(request.url).path, "method": request.method})
            if urlparse(request.url).path.startswith("/api/v1/") else None)
        await self.page.goto(self.args.frontend_url, wait_until="networkidle")
        await self.page.get_by_label("Email", exact=True).fill(email)
        await self.page.get_by_label("Mật khẩu", exact=True).fill(password)
        async with self.page.expect_response(lambda r: urlparse(r.url).path.endswith("/auth/login")
                                             and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Đăng nhập", exact=True).click()
        if (await pending.value).status != 200:
            raise RuntimeError("QA_LOGIN_FAILED")
        await self.page.locator(".app-shell").wait_for()
        password = None
        await self.prepare_sources()

    async def prepare_sources(self):
        await self.upload_source(self.source_path, self.source.title, self.source_chunks)

    def case_source_selection(self):
        return {"document_id": self.qa_document_id}

    async def configure_source_selection(self, document_ids):
        picker = self.page.locator(".source-picker")
        if await picker.count():
            for checkbox in await picker.locator('input[type="checkbox"]').all():
                if await checkbox.is_checked():
                    await checkbox.locator("..").click()
            for document_id in document_ids:
                checkbox = picker.locator('input[data-document-id="' + document_id + '"]')
                if await checkbox.count() != 1:
                    raise RuntimeError("QA_SOURCE_CHECKBOX_NOT_FOUND")
                await checkbox.locator("..").click()
                if not await checkbox.is_checked():
                    raise RuntimeError("QA_SOURCE_SELECTION_FAILED")
        elif len(document_ids) == 1:
            await self.page.get_by_role("combobox").first.select_option(document_ids[0])
        else:
            raise RuntimeError("QA_MULTI_SOURCE_UI_UNAVAILABLE")

    async def read_source_selection(self):
        picker = self.page.locator(".source-picker")
        if await picker.count():
            ids = [await checkbox.input_value() for checkbox in await picker.locator('input[type="checkbox"]').all()
                   if await checkbox.is_checked()]
        else:
            ids = [await self.page.get_by_role("combobox").first.input_value()]
        ids = sorted(ids)
        return {"document_id": ids[0]} if len(ids) == 1 else {"document_ids": ids}

    async def upload_source(self, file_path, title, expected_chunks=None):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.models import DocumentChunk
        self.stage = "source_upload"
        await self.page.get_by_role("button", name="Học liệu", exact=True).click()
        # Keep the title unchanged because the topic planner embeds it.
        await self.page.get_by_label("Tiêu đề học liệu", exact=True).fill(title)
        await self.page.get_by_label("Tệp tài liệu", exact=True).set_input_files(str(file_path))
        started = time.monotonic()
        async with self.page.expect_response(lambda r: "/documents/upload" in r.url
                                             and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Tải lên", exact=True).click()
        response = await pending.value
        if response.status not in (201, 202):
            raise RuntimeError("QA_UPLOAD_FAILED")
        self.qa_document_id = (await response.json())["document_id"]
        metadata = {"qa_document_id": self.qa_document_id, "title": title,
                    "file_sha256": hashlib.sha256(Path(file_path).read_bytes()).hexdigest()}
        self.result.setdefault("qa_documents", []).append(metadata)
        self.save()
        await self.page.get_by_role("row").filter(has_text=title).filter(
            has_text="Sẵn sàng").wait_for(timeout=self.args.max_ingestion_seconds * 1000)
        metadata["ingestion_wall_seconds"] = round(time.monotonic() - started, 3)
        async with get_session_factory()() as db:
            chunks = (await db.execute(select(DocumentChunk).where(
                DocumentChunk.document_id == uuid.UUID(self.qa_document_id)).order_by(DocumentChunk.chunk_index))).scalars().all()
        qa_rows = chunk_rows(chunks)
        self.chunks = {row["id"]: row for row in qa_rows}
        dump(self.out / ("qa-source-chunks-" + self.qa_document_id + ".json"), qa_rows)
        dump(self.out / ("qa-source-policy-" + self.qa_document_id + ".json"), source_policy_evidence(chunks))
        metadata["source_copy_matches_baseline"] = (chunk_fingerprint(qa_rows) == chunk_fingerprint(expected_chunks)
                                                     if expected_chunks is not None else None)
        await self.shot(self.out / ("source-ready-" + self.qa_document_id + ".png"))
        self.save()
        if expected_chunks is not None and not metadata["source_copy_matches_baseline"]:
            raise RuntimeError("QA_SOURCE_CHUNKS_DIFFER_FROM_BASELINE")
        emit("qa_ready", evidence_dir=str(self.out), chunk_count=len(qa_rows),
             ingestion_seconds=metadata["ingestion_wall_seconds"], source_title=title)

    async def inspect_exam(self):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.models import Exam
        from app.schemas.question import closed_book_violation
        exam_id = self.latest_job.get("exam_id")
        if not exam_id:
            return
        async with self.page.expect_response(lambda r: urlparse(r.url).path == "/api/v1/exams/" + exam_id
                                             and r.request.method == "GET") as pending:
            await self.page.get_by_role("button", name="Mở đề thi", exact=True).click()
        response = await pending.value
        if response.status != 200:
            raise RuntimeError("QA_EXAM_READ_FAILED")
        exam = await response.json()
        dump(self.run_dir / "exam.json", exam)
        save_blind_review(self.run_dir, exam)
        await self.page.locator(".exam-detail-head").wait_for()
        questions = exam["questions"]
        checks = self.current["checks"]
        self.current["actual_ability_counts"] = dict(Counter(q["ability_level"] for q in questions))
        self.current["actual_type_counts"] = dict(Counter(q["question_type"] for q in questions))
        self.current["actual_bloom_counts"] = dict(Counter(q["bloom_level"] for q in questions))
        checks["ui_count_matches_saved"] = await self.page.locator(".question-card").count() == len(questions) == self.latest_job["valid_count"]
        checks["type_structure"] = bool(questions) and all(
            (q["question_type"] == "MCQ" and len(q["answers"]) == 4
             and sum(a["is_correct"] is True for a in q["answers"]) == 1)
            or (q["question_type"] == "TRUE_FALSE" and len(q["answers"]) == 1
                and q["answers"][0]["answer_text"] in {"TRUE", "FALSE"})
            or (q["question_type"] == "ESSAY" and len(q["answers"]) == 1
                and bool(q["answers"][0]["answer_text"]) and bool(q["answers"][0]["rubric_json"]))
            for q in questions)
        bad_sources = [q["order_index"] for q in questions for source in q["sources"]
                       if source["chunk_id"] not in self.chunks or
                       self.chunks[source["chunk_id"]]["content"][source["evidence_start"]:source["evidence_end"]] != source["evidence_quote"]]
        self.current["source_failure_indices"] = sorted(set(bad_sources))
        checks["sources_match_qa_document"] = bool(questions) and all(q["sources"] for q in questions) and not bad_sources
        checks["closed_book_structure"] = bool(questions) and all(not closed_book_violation(
            q["stem"], [a["answer_text"] for a in q["answers"]] if q["question_type"] == "MCQ" else []) for q in questions)
        stems = [normalized(q["stem"]) for q in questions]
        checks["no_duplicate_stems"] = bool(stems) and len(set(stems)) == len(stems)
        self.current["near_duplicate_pairs"] = [[questions[i]["order_index"], questions[j]["order_index"]]
            for i in range(len(stems)) for j in range(i + 1, len(stems))
            if SequenceMatcher(None, stems[i], stems[j]).ratio() >= .90]
        checks["exact_matrix_counts"] = self.current["actual_ability_counts"] == self.current["expected_ability_counts"]
        checks["exact_type_counts"] = self.current["actual_type_counts"] == self.current["expected_type_counts"]
        checks["draft_exports_hidden"] = exam["review_status"] == "DRAFT" and all(
            [await self.page.get_by_role("button", name="Tải đề thi " + ext, exact=True).count() == 0 for ext in ("PDF", "DOCX")])
        async with get_session_factory()() as db:
            db_exam = (await db.execute(select(Exam).where(Exam.id == uuid.UUID(exam_id),
                Exam.owner_id == self.qa_teacher_id, Exam.document_id == uuid.UUID(self.qa_document_id)))).scalar_one_or_none()
            checks["qa_owned_draft"] = db_exam is not None and db_exam.review_status == "DRAFT"
        for summary in await self.page.locator(".source-details summary").all():
            await summary.click()
        await self.shot(self.run_dir / "exam-with-evidence.png")

    async def run_case(self, case, repeat):
        from app.core.database import get_session_factory
        from app.models import GenerationJob
        from app.schemas.question import allocate_questions_by_matrix
        await self.ensure_idle()
        self.current = {"case_name": case["case_name"], "repeat": repeat,
                        "baseline_job_id": case["baseline_job_id"], "checks": {}, "progress": [],
                        "manual_quality_review_status": "PENDING", "timings_seconds": {}}
        error_count_before = len(self.result["errors"])
        self.result["runs"].append(self.current)
        self.run_dir = self.out / f"repeat-{repeat:02d}-{case['case_name']}"
        self.run_dir.mkdir()
        self.latest_job = None
        config = {**{key: value for key, value in case["config"].items() if key not in {"document_id", "document_ids"}},
                  **self.case_source_selection()}
        slots = allocate_questions_by_matrix(config["question_count"], config["ability_distribution"], config["question_types"])
        self.current["expected_ability_counts"] = dict(Counter(slot["ability_level"] for slot in slots))
        self.current["expected_type_counts"] = dict(Counter(slot["question_type"] for slot in slots))
        self.stage = "configure"
        started = time.monotonic()
        await self.page.get_by_role("button", name="Tạo đề thi", exact=True).click()
        await self.configure_source_selection(config.get("document_ids") or [config["document_id"]])
        await self.page.get_by_role("spinbutton").fill(str(config["question_count"]))
        await self.page.get_by_role("combobox").last.select_option(config["exam_profile"])
        labels = {"MCQ": "Trắc nghiệm", "TRUE_FALSE": "Đúng / Sai", "ESSAY": "Tự luận"}
        choices = {kind: self.page.locator("label.type-choice").filter(
            has=self.page.locator("strong").filter(has_text=label))
            for kind, label in labels.items()}
        self.current["ui_checkbox_diagnostics"] = {
            kind: {"visible_label_matches": await choice.count()}
            for kind, choice in choices.items()}
        self.save()
        for choice in choices.values():
            if await choice.count() != 1:
                raise RuntimeError("QA_CHECKBOX_LABEL_NOT_UNIQUE")
            checkbox = choice.locator('input[type="checkbox"]')
            if await checkbox.is_checked():
                await choice.click()
            if await checkbox.is_checked():
                raise RuntimeError("QA_CHECKBOX_RESET_FAILED")
        # Preserve selection order: the allocator cycles through the requested list.
        for kind in config["question_types"]:
            checkbox = choices[kind].locator('input[type="checkbox"]')
            await choices[kind].click()
            if not await checkbox.is_checked():
                raise RuntimeError("QA_CHECKBOX_SELECTION_FAILED")
        for key, label in (("trung_binh", "Trung bình"), ("kha", "Khá"), ("gioi", "Giỏi")):
            slider = self.page.get_by_role("slider", name="Tỷ lệ " + label, exact=True)
            await slider.focus()
            await slider.press("Home")
            for _ in range(config["ability_distribution"][key] // 5):
                await slider.press("ArrowRight")
        checkbox_states = {kind: await choice.locator('input[type="checkbox"]').is_checked()
                           for kind, choice in choices.items()}
        configured_ui = {
            **await self.read_source_selection(),
            "question_count": int(await self.page.get_by_role("spinbutton").input_value()),
            "exam_profile": await self.page.get_by_role("combobox").last.input_value(),
            "ability_distribution": {key: int(await self.page.get_by_role("slider", name="Tỷ lệ " + label,
                exact=True).input_value()) for key, label in (("trung_binh", "Trung bình"), ("kha", "Khá"), ("gioi", "Giỏi"))},
            "question_types": [kind for kind in config["question_types"] if checkbox_states[kind]],
            "language": "vi",
        }
        self.current["configured_ui"] = configured_ui
        self.current["checkbox_states"] = checkbox_states
        self.current["checks"]["ui_configuration_exact"] = configured_ui == config and all(
            checked == (kind in config["question_types"]) for kind, checked in checkbox_states.items())
        self.current["checks"]["submit_button_enabled"] = await self.page.get_by_role(
            "button", name="Tạo tác vụ sinh đề", exact=True).is_enabled()
        if not self.current["checks"]["ui_configuration_exact"] or not self.current["checks"]["submit_button_enabled"]:
            raise RuntimeError("QA_UI_CONFIGURATION_MISMATCH")
        await self.shot(self.run_dir / "configuration.png")
        self.current["timings_seconds"]["configure_ui"] = round(time.monotonic() - started, 3)
        if self.args.configure_only:
            self.current["stage"] = "configured-only"
            self.current["generation_submitted"] = False
            self.save()
            emit("configuration_verified", case=case["case_name"], repeat=repeat,
                 config=configured_ui, generation_submitted=False, evidence_dir=str(self.run_dir))
            return
        self.stage = "generation"
        started = time.monotonic()
        async with self.page.expect_response(lambda r: urlparse(r.url).path == "/api/v1/generation-jobs"
                                             and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Tạo tác vụ sinh đề", exact=True).click()
        response = await pending.value
        payload = sanitize_config(response.request.post_data_json)
        self.current["submitted_config"] = payload
        self.current["checks"]["submitted_config_exact"] = payload == config
        self.current["checks"]["idempotency_header_present"] = bool(response.request.headers.get("idempotency-key"))
        if response.status != 202:
            self.current["create_http_status"] = response.status
            self.save()
            raise RuntimeError("QA_JOB_NOT_ACCEPTED")
        self.current["job_id"] = (await response.json())["job_id"]
        self.save()
        marker, last_heartbeat, cancelled_at = None, 0, None
        while True:
            await self.page.wait_for_timeout(1000)
            elapsed = time.monotonic() - started
            job = self.latest_job
            if job:
                state = tuple(job.get(k) for k in ("status", "progress_percent", "valid_count", "failed_count"))
                if state != marker:
                    row = {"elapsed_seconds": round(elapsed, 3), **{key: job.get(key) for key in
                        ("status", "progress_percent", "valid_count", "failed_count", "error_code")}}
                    self.current["progress"].append(row)
                    marker = state
                    self.save()
                    emit("progress", case=case["case_name"], repeat=repeat, **row)
                if job["status"] in TERMINAL:
                    break
                if elapsed >= self.args.max_job_seconds and cancelled_at is None:
                    self.current["deadline_exceeded"] = True
                    await self.page.get_by_role("button", name="Hủy tác vụ", exact=True).click()
                    cancelled_at = time.monotonic()
                if cancelled_at and time.monotonic() - cancelled_at > 120:
                    break
            elif elapsed > 90:
                self.current["poll_never_received_job"] = True
                break
            if elapsed - last_heartbeat >= 20:
                emit("waiting", case=case["case_name"], repeat=repeat,
                     elapsed_seconds=round(elapsed, 1), status=job.get("status") if job else None)
                last_heartbeat = elapsed
        self.current["generation_wall_seconds"] = round(time.monotonic() - started, 3)
        self.current["final_job"] = self.latest_job
        async with get_session_factory()() as db:
            job = await db.get(GenerationJob, uuid.UUID(self.current["job_id"]))
            evidence = job_evidence(job)
            dump(self.run_dir / "job.json", evidence)
            self.current["metrics"] = evidence["metrics"]
            self.current["semantic_review_enabled"] = evidence["checkpoint"].get("semantic_review_enabled")
            self.current["source_policy_version"] = evidence["checkpoint"].get("source_policy_version")
            self.current["source_policy_summary"] = evidence["checkpoint"].get("source_policy_summary")
            self.current["stage_timings"] = {key: value for key, value in evidence["checkpoint"].items()
                                             if "timing" in key}
            self.current["checks"]["terminal_observed"] = job.status in TERMINAL
            self.current["checks"]["requested_count_met"] = job.status == "SUCCEEDED" and job.valid_count == config["question_count"]
            self.current["checks"]["qa_job_owner"] = job.owner_id == self.qa_teacher_id
        await self.shot(self.run_dir / "job-final.png")
        if not self.current["checks"]["terminal_observed"]:
            self.save()
            raise RuntimeError("QA_JOB_REMAINS_ACTIVE")
        self.stage = "inspect"
        started = time.monotonic()
        if self.latest_job and self.latest_job.get("exam_id"):
            await self.inspect_exam()
        self.current["timings_seconds"]["inspect_ui"] = round(time.monotonic() - started, 3)
        self.current["checks"]["no_browser_or_api_errors"] = len(self.result["errors"]) == error_count_before
        self.current["stage"] = "complete"
        self.save()
        emit("run_complete", case=case["case_name"], repeat=repeat, status=job.status,
             valid_count=job.valid_count, requested_count=job.requested_count,
             wall_seconds=self.current["generation_wall_seconds"], evidence_dir=str(self.run_dir))
        if job.error_code in {"PROVIDER_UNAVAILABLE", "PROVIDER_QUOTA_EXHAUSTED"}:
            raise RuntimeError("PROVIDER_BLOCKED_STOPPING_REPLAYS")

    async def execute(self):
        browser = None
        try:
            await self.snapshot()
            if self.args.run or self.args.configure_only:
                if os.environ.get("QA_PLAYWRIGHT_PATH"):
                    sys.path.insert(0, os.environ["QA_PLAYWRIGHT_PATH"])
                from playwright.async_api import async_playwright
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch(headless=True, executable_path=os.environ.get("QA_CHROME_PATH"))
                    try:
                        self.result["runtime"]["browser"] = browser.version
                        await self.setup(browser)
                        for repeat in range(1, self.args.repeats + 1):
                            for case in self.cases:
                                await self.run_case(case, repeat)
                        if self.args.control_fixture:
                            control_path = Path(self.args.control_fixture).resolve()
                            await self.upload_source(control_path, "QA rich teaching control " + self.run_id)
                            self.result["control_note"] = (
                                "Different teaching source: a source sufficiency control, "
                                "not a paired replay or an estimate of improvement on the original source.")
                            for repeat in range(1, self.args.repeats + 1):
                                for original_case in self.cases:
                                    control_case = {"case_name": "rich-" + original_case["case_name"],
                                                    "baseline_job_id": None, "config": original_case["config"]}
                                    await self.run_case(control_case, repeat)
                        if self.args.configure_only:
                            from sqlalchemy import select, func
                            from app.core.database import get_session_factory
                            from app.models import GenerationJob
                            async with get_session_factory()() as db:
                                count = (await db.execute(select(func.count(GenerationJob.id)).where(
                                    GenerationJob.owner_id == self.qa_teacher_id))).scalar_one()
                            self.result["qa_generation_jobs_created"] = count
                            if count:
                                raise RuntimeError("CONFIGURE_ONLY_UNEXPECTED_JOB")
                    except Exception:
                        if self.page:
                            try:
                                await self.shot((self.run_dir if self.current else self.out) / "failure.png")
                            except Exception:
                                self.result["failure_screenshot_unavailable"] = True
                        raise
                    finally:
                        await browser.close()
                        browser = None
        except Exception as error:
            self.result["failure"] = {"stage": self.stage, "type": type(error).__name__,
                "frames": [{"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                           for frame in traceback.extract_tb(error.__traceback__)]}
            for marker, category in (("strict mode violation", "LOCATOR_NOT_UNIQUE"),
                                     ("not a checkbox", "LOCATOR_NOT_CHECKBOX"),
                                     ("Timeout", "ACTION_TIMEOUT"),
                                     ("intercepts pointer events", "POINTER_INTERCEPTED")):
                if marker in str(error):
                    self.result["failure"]["category"] = category
                    break
            if re.fullmatch(r"[A-Z_]{3,80}", str(error)):
                self.result["failure"]["code"] = str(error)
            if self.current is not None:
                self.current["failure"] = self.result["failure"]
            emit("failed", stage=self.stage, failure_type=type(error).__name__, evidence_dir=str(self.out))
            return 1
        finally:
            self.result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
            required = {"submitted_config_exact", "idempotency_header_present", "terminal_observed",
                        "requested_count_met", "qa_job_owner", "ui_count_matches_saved", "type_structure",
                        "sources_match_qa_document", "closed_book_structure", "no_duplicate_stems",
                        "exact_matrix_counts", "exact_type_counts", "draft_exports_hidden", "qa_owned_draft",
                        "no_browser_or_api_errors"}
            required.update(getattr(self, "extra_required_checks", set()))
            expected = self.args.repeats * len(self.cases) * (2 if self.args.control_fixture else 1)
            self.result["all_runs_met_technical_checks"] = bool(self.args.run) and len(self.result["runs"]) == expected and all(
                run.get("stage") == "complete" and all(run["checks"].get(key) is True for key in required)
                for run in self.result["runs"])
            self.result["all_configurations_verified"] = bool(self.args.configure_only) and self.result.get(
                "qa_generation_jobs_created") == 0 and len(self.result["runs"]) == expected and all(
                    run.get("stage") == "configured-only" and run["checks"].get("ui_configuration_exact") is True
                    and run["checks"].get("submit_button_enabled") is True for run in self.result["runs"])
            self.save()
        emit("complete", evidence_dir=str(self.out), mode=self.result["mode"],
             all_runs_met_technical_checks=self.result["all_runs_met_technical_checks"],
             all_configurations_verified=self.result["all_configurations_verified"])
        if self.args.configure_only:
            return 0 if self.result["all_configurations_verified"] else 1
        return 0 if not self.args.run or self.result["all_runs_met_technical_checks"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot-only", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--configure-only", action="store_true",
                      help="Create isolated QA source and verify all UI fields without submitting any generation job")
    parser.add_argument("--case-json", help="JSON list of {case_name, baseline_job_id?, config} or {cases: [...]}")
    parser.add_argument("--control-fixture", help="Optional rich teaching source uploaded as a separate QA control after the exact cases")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-job-seconds", type=int, default=720)
    parser.add_argument("--max-ingestion-seconds", type=int, default=900)
    parser.add_argument("--frontend-url", default="http://localhost:3000")
    parser.add_argument("--output", help="New evidence directory; existing directories are never overwritten")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 5 or args.max_job_seconds < 30 or args.max_ingestion_seconds < 30:
        parser.error("repeats must be 1..5 and both deadlines must be at least 30 seconds")
    try:
        return asyncio.run(TheoryProbe(args).execute())
    except Exception as error:
        emit("failed", stage="prepare", failure_type=type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
