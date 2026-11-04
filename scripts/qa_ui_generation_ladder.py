"""Sequential real-browser generation probes: 5, 10, 15 and 20 MCQ.

Run from backend with its Python while BE/FE/provider are running, for example:
    python ../scripts/qa_ui_generation_ladder.py --counts 5 10 15 20

QA_PLAYWRIGHT_PATH may point to a temporary Playwright installation and
QA_CHROME_PATH to an existing Chromium executable. The script creates one new
QA teacher and uploads one lesson, then drives the real UI for every job. It
never changes existing accounts, reviews/exports exams, deletes data or records
auth payloads, browser storage, HAR or traces. All generated artifacts stay DRAFT.
Technical acceptance is separate from the manual educational quality review.
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import re
import secrets
import sys
import time
import unicodedata
from urllib.parse import urlparse
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
if os.environ.get("QA_PLAYWRIGHT_PATH"):
    sys.path.insert(0, os.environ["QA_PLAYWRIGHT_PATH"])

from playwright.async_api import async_playwright
from sqlalchemy import select
from app.core.config import settings
from app.core.database import get_session_factory
from app.core.security import hash_password
from app.models import DocumentChunk, Exam, GenerationJob, User
from app.schemas.question import allocate_questions_by_matrix, closed_book_violation

MATRIX = {"trung_binh": 40, "kha": 40, "gioi": 20}
TERMINAL = {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}
PROVIDER_BLOCKED = {"PROVIDER_UNAVAILABLE", "PROVIDER_QUOTA_EXHAUSTED"}
FIXTURE = "backend/tests/fixtures/software_engineering_lesson_vi.txt"
LOCAL_TZ = timezone(timedelta(hours=7))


def emit(event, **data):
    print(json.dumps({"event": event, **data}, ensure_ascii=True), flush=True)


def package_version(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def normalized_stem(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold()))


def parse_counts(values):
    counts = [int(part) for value in values for part in value.split(",") if part.strip()]
    if not counts or any(count < 1 or count > 50 for count in counts) or len(counts) != len(set(counts)):
        raise ValueError("Counts must be distinct integers from 1 to 50")
    return counts


class LadderProbe:
    def __init__(self, counts, max_job_seconds):
        self.counts = counts
        self.max_job_seconds = max_job_seconds
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
        self.out = ROOT / "Document" / "evidence" / ("generation-ladder-" + self.run_id)
        self.out.mkdir(parents=True, exist_ok=False)
        self.email = f"qa-ladder-{self.run_id.lower()}@example.com"
        self.password = secrets.token_urlsafe(24)
        self.current = None
        self.latest_job = None
        self.page = None
        self.stage = "prepare"
        self.result = {
            "run_id": self.run_id,
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "requested_counts": counts,
            "matrix": MATRIX,
            "question_types": ["MCQ"],
            "exam_profile": "BALANCED",
            "fixture": FIXTURE,
            "setup_checks": {},
            "runs": [],
            "network_errors": [],
            "request_failures": [],
            "page_errors": [],
            "console_errors": [],
            "configuration": {
                "primary_provider": settings.GENERATION_PRIMARY_PROVIDER,
                "primary_model": settings.NINEROUTER_GENERATION_MODEL
                if settings.GENERATION_PRIMARY_PROVIDER == "ninerouter" else settings.GEMINI_GENERATION_MODEL,
                "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
                "fallback_enabled": settings.GENERATION_FALLBACK_ENABLED,
                "pacing_enabled": settings.GENERATION_QUOTA_PACING_ENABLED,
                "ninerouter_batch_size": settings.NINEROUTER_BATCH_SIZE,
                "ninerouter_rpm_budget": settings.NINEROUTER_GENERATION_RPM_BUDGET,
                "ninerouter_tpm_budget": settings.NINEROUTER_GENERATION_TPM_BUDGET,
                "chunk_target_tokens": settings.CHUNK_TARGET_TOKENS,
                "chunk_overlap_tokens": settings.CHUNK_OVERLAP_TOKENS,
            },
            "runtime": {"python": platform.python_version(), "os": platform.platform(),
                        "httpx": package_version("httpx"), "playwright": package_version("playwright"),
                        "chromadb": package_version("chromadb")},
            "manual_quality_review_required": True,
            "cache_policy": "Existing embedding cache retained; one document reused across sequential jobs",
        }

    def save(self):
        (self.out / "result.json").write_text(
            json.dumps(self.result, ensure_ascii=False, indent=2), encoding="utf-8")
        if self.current is not None:
            (self.run_dir / "result.json").write_text(
                json.dumps(self.current, ensure_ascii=False, indent=2), encoding="utf-8")

    @property
    def run_dir(self):
        return self.out / f"per-{self.current['requested_count']}"

    async def screenshot(self, path, full_page=True):
        await self.page.screenshot(path=str(path), full_page=full_page,
                                   mask=[self.page.locator('input[type="password"]')])

    def record_error(self, key, row):
        self.result[key].append(row)
        if self.current is not None:
            self.current[key].append(row)

    async def on_response(self, response):
        path = urlparse(response.url).path
        if not path.startswith("/api/v1/"):
            return
        if response.status >= 400:
            self.record_error("network_errors", {
                "path": path, "method": response.request.method, "status": response.status})
        if self.current is None or response.status != 200 or response.request.method != "GET":
            return
        job_id = self.current.get("job_id")
        if job_id and path == f"/api/v1/generation-jobs/{job_id}":
            try:
                data = await response.json()
            except Exception:
                self.current["poll_response_parse_error"] = True
                return
            if isinstance(data, dict) and data.get("job_id") == job_id:
                self.latest_job = data

    def on_request_failed(self, request):
        path = urlparse(request.url).path
        if path.startswith("/api/v1/"):
            self.record_error("request_failures", {"path": path, "method": request.method})

    async def setup(self, browser):
        self.result["runtime"]["browser"] = browser.version
        async with get_session_factory()() as db:
            user = User(id=uuid.uuid4(), email=self.email, password_hash=hash_password(self.password),
                        full_name="QA Generation Ladder " + self.run_id, role="teacher",
                        must_change_password=False)
            db.add(user)
            await db.commit()
            self.result["qa_teacher_id"] = str(user.id)
        self.stage = "login"
        context = await browser.new_context(viewport={"width": 1440, "height": 1000},
                                            timezone_id="Asia/Ho_Chi_Minh")
        self.page = await context.new_page()
        self.page.set_default_timeout(20000)
        self.page.on("response", self.on_response)
        self.page.on("requestfailed", self.on_request_failed)
        self.page.on("pageerror", lambda error: self.record_error("page_errors", {"type": type(error).__name__}))
        self.page.on("console", lambda message: self.record_error("console_errors", {"type": "error"})
                     if message.type == "error" else None)
        await self.page.goto("http://localhost:3000", wait_until="networkidle")
        self.result["setup_checks"]["no_self_registration"] = await self.page.get_by_role("link", name="Đăng ký", exact=True).count() == 0
        await self.page.get_by_label("Email", exact=True).fill(self.email)
        await self.page.get_by_label("Mật khẩu", exact=True).fill(self.password)
        async with self.page.expect_response(lambda r: r.url.endswith("/auth/login") and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Đăng nhập", exact=True).click()
        login_response = await pending.value
        if login_response.status != 200:
            raise RuntimeError("QA_LOGIN_FAILED")
        await self.page.locator(".app-shell").wait_for()
        self.result["setup_checks"]["login"] = True
        self.result["setup_checks"]["teacher_admin_menu_hidden"] = await self.page.get_by_role("button", name="Giảng viên", exact=True).count() == 0
        self.stage = "upload"
        await self.page.get_by_role("button", name="Học liệu", exact=True).click()
        title = "QA Generation Ladder - Kỹ thuật phần mềm " + self.run_id
        await self.page.get_by_label("Tiêu đề học liệu", exact=True).fill(title)
        await self.page.get_by_label("Tệp tài liệu", exact=True).set_input_files(str(ROOT / FIXTURE))
        started = time.monotonic()
        async with self.page.expect_response(lambda r: "/documents/upload" in r.url and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Tải lên", exact=True).click()
        uploaded_response = await pending.value
        if uploaded_response.status not in (201, 202):
            raise RuntimeError("QA_UPLOAD_FAILED")
        uploaded = await uploaded_response.json()
        self.result["document_id"] = uploaded["document_id"]
        self.result["setup_checks"]["upload_accepted"] = True
        await self.page.get_by_role("row").filter(has_text=title).filter(has_text="Sẵn sàng").wait_for(timeout=180000)
        self.result["ingestion_wall_seconds"] = round(time.monotonic() - started, 3)
        self.result["setup_checks"]["document_ready"] = True
        async with get_session_factory()() as db:
            self.chunks = {str(chunk.id): chunk for chunk in (await db.execute(
                select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(self.result["document_id"]))
            )).scalars()}
        self.result["indexed_chunk_count"] = len(self.chunks)
        await self.screenshot(self.out / "document-ready.png")
        self.save()
        emit("ready", evidence_dir=str(self.out), chunk_count=len(self.chunks),
             ingestion_seconds=self.result["ingestion_wall_seconds"])

    async def collect_checkpoint(self):
        async with get_session_factory()() as db:
            job = await db.get(GenerationJob, uuid.UUID(self.current["job_id"]))
            if job is None:
                self.current["checkpoint_missing"] = True
                return
            checkpoint = job.checkpoint_json or {}
            self.current["checkpoint"] = {key: checkpoint[key] for key in (
                "exam_id", "accepted_slot_indices", "completed_batches", "valid_questions",
                "rejection_counts", "provider_events", "question_provenance") if key in checkpoint}
            events = checkpoint.get("provider_events", [])
            self.current["metrics"] = {
                "provider_model": job.provider_model, "provider_call_count": job.attempt_count,
                "repair_batches": job.repair_count,
                "provider_models": dict(Counter(event.get("model", "unknown") for event in events)),
                "provider_http_statuses": dict(Counter(str(event.get("http_status")) for event in events)),
                "provider_total_tokens": sum(event.get("total_tokens", 0) for event in events),
                "request_latency_seconds": round(sum(event.get("request_latency_ms", 0) for event in events) / 1000, 3),
                "quota_wait_seconds": round(sum(event.get("quota_wait_ms", 0) for event in events) / 1000, 3),
                "local_start": job.created_at.astimezone(LOCAL_TZ).isoformat(),
                "local_end": job.completed_at.astimezone(LOCAL_TZ).isoformat() if job.completed_at else None,
                "db_status": job.status,
            }

    async def inspect_exam(self, exam_id):
        self.stage = "inspect_exam"
        async with self.page.expect_response(lambda r: urlparse(r.url).path == f"/api/v1/exams/{exam_id}" and r.request.method == "GET") as pending:
            await self.page.get_by_role("button", name="Mở đề thi", exact=True).click()
        response = await pending.value
        if response.status != 200:
            raise RuntimeError("QA_OPEN_EXAM_FAILED")
        exam = await response.json()
        (self.run_dir / "exam.json").write_text(json.dumps(exam, ensure_ascii=False, indent=2), encoding="utf-8")
        await self.page.locator(".exam-detail-head").wait_for()
        questions = exam["questions"]
        self.current["exam_id"] = exam["id"]
        self.current["actual_question_count"] = len(questions)
        self.current["actual_ability_counts"] = dict(Counter(q["ability_level"] for q in questions))
        self.current["actual_bloom_counts"] = dict(Counter(q["bloom_level"] for q in questions))
        self.current["correct_position_counts"] = dict(Counter(
            a["option_order"] for q in questions for a in q["answers"] if a["is_correct"] is True))
        checks = self.current["checks"]
        checks["ui_count_matches_saved"] = await self.page.locator(".question-card").count() == len(questions) == self.latest_job["valid_count"]
        checks["all_questions_mcq"] = bool(questions) and all(q["question_type"] == "MCQ" for q in questions)
        checks["four_options_one_correct"] = bool(questions) and all(
            len(q["answers"]) == 4 and sum(a["is_correct"] is True for a in q["answers"]) == 1 for q in questions)
        checks["all_questions_have_sources"] = bool(questions) and all(q["sources"] for q in questions)
        bad_sources = [q["order_index"] for q in questions for source in q["sources"]
                       if source["chunk_id"] not in self.chunks or
                       self.chunks[source["chunk_id"]].content[source["evidence_start"]:source["evidence_end"]] != source["evidence_quote"]]
        checks["source_document_and_offsets_match"] = bool(questions) and checks["all_questions_have_sources"] and not bad_sources
        self.current["source_failure_question_indices"] = sorted(set(bad_sources))
        checks["closed_book_structure"] = bool(questions) and all(not closed_book_violation(
            q["stem"], [answer["answer_text"] for answer in q["answers"]]) for q in questions)
        stems = [normalized_stem(q["stem"]) for q in questions]
        checks["no_duplicate_stems"] = bool(stems) and len(stems) == len(set(stems))
        self.current["near_duplicate_question_pairs"] = [
            [questions[left]["order_index"], questions[right]["order_index"]]
            for left in range(len(stems)) for right in range(left + 1, len(stems))
            if SequenceMatcher(None, stems[left], stems[right]).ratio() >= .90]
        checks["exact_matrix_counts"] = self.current["actual_ability_counts"] == self.current["expected_ability_counts"]
        checks["draft_export_hidden"] = (exam["review_status"] == "DRAFT" and
            await self.page.get_by_role("button", name="Tải đề thi PDF", exact=True).count() == 0 and
            await self.page.get_by_role("button", name="Tải đề thi DOCX", exact=True).count() == 0)
        for detail in await self.page.locator(".source-details summary").all():
            await detail.click()
        checks["all_evidence_drawers_open"] = bool(questions) and await self.page.locator(".source-details[open]").count() == len(questions)
        await self.screenshot(self.run_dir / "exam-with-evidence.png")
        async with get_session_factory()() as db:
            db_exam = await db.get(Exam, uuid.UUID(exam["id"]))
            checks["final_db_draft"] = db_exam is not None and db_exam.review_status == "DRAFT"

    async def run_count(self, count):
        self.current = {"requested_count": count, "checks": {}, "progress": [],
                        "network_errors": [], "request_failures": [], "page_errors": [], "console_errors": []}
        self.result["runs"].append(self.current)
        self.run_dir.mkdir(exist_ok=False)
        self.latest_job = None
        expected = Counter(slot["ability_level"] for slot in allocate_questions_by_matrix(count, MATRIX, ["MCQ"]))
        self.current["expected_ability_counts"] = dict(expected)
        self.stage = "configure"
        await self.page.get_by_role("button", name="Tạo đề thi", exact=True).click()
        await self.page.get_by_role("combobox").first.select_option(self.result["document_id"])
        await self.page.get_by_role("spinbutton").fill(str(count))
        await self.page.get_by_role("combobox").nth(1).select_option("BALANCED")
        await self.screenshot(self.run_dir / "configuration.png")
        self.stage = "generation"
        started = time.monotonic()
        async with self.page.expect_response(lambda r: urlparse(r.url).path == "/api/v1/generation-jobs" and r.request.method == "POST") as pending:
            await self.page.get_by_role("button", name="Tạo tác vụ sinh đề", exact=True).click()
        response = await pending.value
        self.current["submitted_config"] = response.request.post_data_json
        self.current["checks"]["idempotency_header_present"] = bool(response.request.headers.get("idempotency-key"))
        self.current["checks"]["job_accepted"] = response.status == 202
        payload = self.current["submitted_config"]
        self.current["checks"]["submitted_config_exact"] = (
            payload.get("question_count") == count and payload.get("ability_distribution") == MATRIX and
            payload.get("question_types") == ["MCQ"] and payload.get("exam_profile") == "BALANCED" and
            payload.get("document_id") == self.result["document_id"])
        if response.status != 202:
            self.current["failure_code"] = (await response.json()).get("code", "JOB_NOT_ACCEPTED")
            self.current["checks"]["requested_count_accepted"] = False
            self.save()
            return True
        self.current["job_id"] = (await response.json())["job_id"]
        marker, last_heartbeat, refreshed, cancellation_started = None, 0, False, None
        while True:
            await self.page.wait_for_timeout(1000)
            elapsed = time.monotonic() - started
            if self.latest_job:
                job = self.latest_job
                state = tuple(job[key] for key in ("status", "progress_percent", "valid_count", "failed_count"))
                if state != marker:
                    snapshot = {"elapsed_seconds": round(elapsed, 3), **{key: job[key] for key in (
                        "status", "progress_percent", "valid_count", "failed_count", "error_code")}}
                    self.current["progress"].append(snapshot)
                    marker = state
                    self.save()
                    emit("progress", count=count, **snapshot)
                if job["status"] in TERMINAL:
                    break
                if elapsed >= 15 and not refreshed:
                    await self.page.reload(wait_until="networkidle")
                    await self.page.get_by_role("button", name="Tiến trình", exact=True).click()
                    await self.page.get_by_role("heading", name="Job #" + self.current["job_id"][:8], exact=True).wait_for()
                    self.current["checks"]["refresh_restores_same_job"] = True
                    refreshed = True
                if elapsed >= self.max_job_seconds and cancellation_started is None:
                    self.current["deadline_exceeded"] = True
                    cancellation_started = time.monotonic()
                    await self.page.get_by_role("button", name="Hủy tác vụ", exact=True).click()
                if cancellation_started and time.monotonic() - cancellation_started > 120:
                    self.current["cancellation_did_not_reach_terminal"] = True
                    break
            elif elapsed > 90:
                self.current["poll_never_received_job"] = True
                break
            if elapsed - last_heartbeat >= 20:
                emit("waiting", count=count, elapsed_seconds=round(elapsed, 1),
                     status=self.latest_job.get("status") if self.latest_job else None)
                last_heartbeat = elapsed
        self.current["generation_wall_seconds"] = round(time.monotonic() - started, 3)
        self.current["final_job"] = self.latest_job
        self.current["checks"]["requested_count_accepted"] = bool(self.latest_job) and (
            self.latest_job["status"] == "SUCCEEDED" and self.latest_job["valid_count"] == count)
        self.current["checks"]["terminal_observed"] = bool(self.latest_job) and self.latest_job["status"] in TERMINAL
        at_95 = next((row["elapsed_seconds"] for row in self.current["progress"] if row["progress_percent"] == 95), None)
        if at_95 is not None:
            self.current["time_at_95_percent_seconds"] = round(self.current["generation_wall_seconds"] - at_95, 3)
        if not refreshed and self.latest_job:
            # A fast five-question job may finish before the in-flight refresh.
            # Still verify recovery of its stored job in the same browser tab.
            await self.page.reload(wait_until="networkidle")
            await self.page.get_by_role("button", name="Tiến trình", exact=True).click()
            await self.page.get_by_role("heading", name="Job #" + self.current["job_id"][:8], exact=True).wait_for()
            self.current["checks"]["refresh_restores_same_job"] = True
        await self.screenshot(self.run_dir / "job-final.png")
        await self.collect_checkpoint()
        if self.current["checks"]["terminal_observed"] and self.latest_job.get("exam_id"):
            await self.inspect_exam(self.latest_job["exam_id"])
        self.current["checks"]["no_browser_or_api_errors"] = not any(self.current[key] for key in (
            "network_errors", "request_failures", "page_errors", "console_errors"))
        self.current["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        self.current["stage"] = "complete"
        self.save()
        emit("run_complete", count=count, status=self.latest_job.get("status") if self.latest_job else None,
             valid_count=self.latest_job.get("valid_count") if self.latest_job else None,
             wall_seconds=self.current["generation_wall_seconds"], evidence_dir=str(self.run_dir))
        return self.current["checks"]["terminal_observed"]

    async def execute(self):
        emit("prepared", evidence_dir=str(self.out), counts=self.counts)
        blocked_reason = None
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, executable_path=os.environ.get("QA_CHROME_PATH"))
            try:
                await self.setup(browser)
                for count in self.counts:
                    if blocked_reason:
                        self.result["runs"].append({"requested_count": count, "stage": "skipped",
                                                    "reason": blocked_reason})
                        continue
                    try:
                        safe_to_continue = await self.run_count(count)
                        if not safe_to_continue:
                            blocked_reason = "Previous job is not terminal; refusing overlapping generation jobs"
                        elif self.latest_job and self.latest_job.get("error_code") in PROVIDER_BLOCKED:
                            blocked_reason = "Provider unavailable or daily quota exhausted in previous job"
                    except Exception as error:
                        self.current["failure_type"] = type(error).__name__
                        self.current["stage"] = self.stage
                        self.save()
                        await self.screenshot(self.run_dir / "failure.png")
                        emit("run_failed", count=count, stage=self.stage, failure_type=type(error).__name__)
                        # Continue only if no previous job is still active in the database.
                        if self.current.get("job_id"):
                            async with get_session_factory()() as db:
                                job = await db.get(GenerationJob, uuid.UUID(self.current["job_id"]))
                                if job is not None and job.status not in TERMINAL:
                                    blocked_reason = "UI probe failed while generation job remains active"
                        if blocked_reason is None:
                            await self.page.reload(wait_until="networkidle")
            except Exception as error:
                self.result["setup_failure"] = {"stage": self.stage, "failure_type": type(error).__name__}
                if self.page:
                    await self.screenshot(self.out / "setup-failure.png")
                emit("setup_failed", stage=self.stage, failure_type=type(error).__name__)
            finally:
                self.current = None
                self.result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
                required = ("requested_count_accepted", "submitted_config_exact", "source_document_and_offsets_match",
                            "exact_matrix_counts", "four_options_one_correct", "no_duplicate_stems",
                            "draft_export_hidden", "final_db_draft", "no_browser_or_api_errors")
                self.result["all_runs_met_technical_checks"] = len(self.result["runs"]) == len(self.counts) and all(
                    run.get("stage") == "complete" and all(run.get("checks", {}).get(key) is True for key in required)
                    for run in self.result["runs"])
                self.save()
                await browser.close()
        emit("complete", evidence_dir=str(self.out),
             all_runs_met_technical_checks=self.result["all_runs_met_technical_checks"])
        return 0 if self.result["all_runs_met_technical_checks"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", nargs="+", default=["5", "10", "15", "20"],
                        help="Sequential counts, separated by spaces or commas")
    parser.add_argument("--max-job-seconds", type=int, default=720,
                        help="Cancel a QA job after this many seconds, then wait up to 120 seconds for terminal")
    args = parser.parse_args()
    try:
        counts = parse_counts(args.counts)
    except ValueError:
        parser.error("--counts must contain distinct integers between 1 and 50")
    if args.max_job_seconds < 30:
        parser.error("--max-job-seconds must be at least 30")
    return asyncio.run(LadderProbe(counts, args.max_job_seconds).execute())


if __name__ == "__main__":
    raise SystemExit(main())
