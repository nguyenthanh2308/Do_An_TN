"""Real-browser UI probe; creates only new QA accounts and artifacts.

Run from backend with its Python. Playwright may be supplied via QA_PLAYWRIGHT_PATH.
Credentials stay in memory. No trace/HAR is recorded because those contain tokens.
After generation, inspect exam.json and create review.allow or review.skip in the
run directory. Approval is for this QA artifact only, not academic acceptance.
"""
import asyncio
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import secrets
import sys
import time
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
from app.models import User, DocumentChunk, GenerationJob
from app.schemas.question import closed_book_violation

RUN = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "Document" / "evidence" / ("ui20-" + RUN)
OUT.mkdir(parents=True, exist_ok=False)
RESULT = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "requested_count": 20,
          "matrix": {"trung_binh": 40, "kha": 40, "gioi": 20},
          "profile": "BALANCED", "fixture": "backend/tests/fixtures/software_engineering_lesson_vi.txt",
          "primary_model": settings.NINEROUTER_GENERATION_MODEL if settings.GENERATION_PRIMARY_PROVIDER == "ninerouter" else settings.GEMINI_GENERATION_MODEL,
          "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
          "pacing_enabled": settings.GENERATION_QUOTA_PACING_ENABLED,
          "checks": {}, "network_errors": [], "page_errors": [], "progress": []}
PASSWORDS = [secrets.token_urlsafe(24) for _ in range(3)]
latest_job = None
last_exam = None
stage = "prepare"


def emit(event, **data):
    print(json.dumps({"event": event, **data}, ensure_ascii=True), flush=True)


def save():
    (OUT / "result.json").write_text(json.dumps(RESULT, ensure_ascii=False, indent=2), encoding="utf-8")


async def shot(page, name):
    await page.screenshot(path=str(OUT / name), full_page=True,
                          mask=[page.locator('input[type="password"]')])


async def response_handler(response):
    global latest_job, last_exam
    from urllib.parse import urlparse
    path = urlparse(response.url).path
    if not path.startswith("/api/v1/"):
        return
    if response.status >= 400:
        RESULT["network_errors"].append({"path": path, "method": response.request.method, "status": response.status})
    if response.status != 200:
        return
    if path.startswith("/api/v1/generation-jobs/") and response.request.method == "GET":
        data = await response.json()
        if isinstance(data, dict) and "job_id" in data:
            latest_job = data
    if path.startswith("/api/v1/exams/") and response.request.method == "GET" and "/export" not in path:
        data = await response.json()
        if isinstance(data, dict) and "questions" in data:
            last_exam = data


async def login(page, email, password):
    await page.get_by_label("Email", exact=True).fill(email)
    await page.get_by_label("Mật khẩu", exact=True).fill(password)
    async with page.expect_response(lambda r: r.url.endswith("/auth/login") and r.request.method == "POST") as pending:
        await page.get_by_role("button", name="Đăng nhập", exact=True).click()
    assert (await pending.value).status == 200
    await page.locator(".app-shell").wait_for()


async def main():
    global stage, latest_job, last_exam
    admin_email, teacher_email = f"qa-admin-{RUN.lower()}@example.com", f"qa-teacher-{RUN.lower()}@example.com"
    async with get_session_factory()() as db:
        account = User(id=uuid.uuid4(), email=admin_email, password_hash=hash_password(PASSWORDS[0]),
                       full_name="QA UI20 " + RUN, role="admin", must_change_password=False)
        db.add(account)
        await db.commit()
        RESULT["qa_admin_id"] = str(account.id)
    emit("prepared", evidence_dir=str(OUT))
    async with async_playwright() as pw:
        chrome = os.environ.get("QA_CHROME_PATH")
        browser = await pw.chromium.launch(headless=True, executable_path=chrome)
        RESULT["browser"] = browser.version
        context = await browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page = await context.new_page()
        page.set_default_timeout(20000)
        page.on("response", response_handler)
        page.on("pageerror", lambda e: RESULT["page_errors"].append(type(e).__name__))
        page.on("dialog", lambda dialog: dialog.accept())
        try:
            stage = "admin_login"
            await page.goto("http://localhost:3000", wait_until="networkidle")
            RESULT["checks"]["no_self_registration"] = await page.get_by_role("link", name="Đăng ký", exact=True).count() == 0
            await login(page, admin_email, PASSWORDS[0])
            await page.get_by_role("button", name="Giảng viên", exact=True).click()
            stage = "create_teacher"
            await page.get_by_label("Email", exact=True).fill(teacher_email)
            await page.get_by_label("Họ và tên", exact=True).fill("QA Teacher UI20 " + RUN)
            await page.get_by_label("Mật khẩu tạm thời", exact=True).fill(PASSWORDS[1])
            async with page.expect_response(lambda r: r.url.endswith("/admin/teachers") and r.request.method == "POST") as pending:
                await page.get_by_role("button", name="Cấp tài khoản", exact=True).click()
            response = await pending.value
            RESULT["checks"]["admin_created_teacher"] = response.status == 201
            await page.get_by_role("button", name="Đăng xuất", exact=True).click()
            await login(page, teacher_email, PASSWORDS[1])
            stage = "mandatory_password_change"
            await page.get_by_role("dialog").wait_for()
            RESULT["checks"]["mandatory_password_gate"] = await page.get_by_role("heading", name="Cần đổi mật khẩu lần đầu").count() == 1
            await page.get_by_label("Mật khẩu hiện tại", exact=True).fill(PASSWORDS[1])
            await page.get_by_label("Mật khẩu mới", exact=True).fill(PASSWORDS[2])
            await page.get_by_label("Xác nhận mật khẩu mới", exact=True).fill(PASSWORDS[2])
            async with page.expect_response(lambda r: r.url.endswith("/auth/change-password")) as pending:
                await page.get_by_role("button", name="Lưu mật khẩu mới", exact=True).click()
            RESULT["checks"]["changed_password"] = (await pending.value).status == 200
            await page.get_by_role("heading", name="Đăng nhập", exact=True).wait_for()
            await login(page, teacher_email, PASSWORDS[2])
            RESULT["checks"]["teacher_admin_menu_hidden"] = await page.get_by_role("button", name="Giảng viên", exact=True).count() == 0
            stage = "upload"
            await page.get_by_role("button", name="Học liệu", exact=True).click()
            title = "QA UI20 - Học liệu kỹ thuật phần mềm " + RUN
            await page.get_by_label("Tiêu đề học liệu", exact=True).fill(title)
            await page.get_by_label("Tệp tài liệu", exact=True).set_input_files(str(ROOT / RESULT["fixture"]))
            start = time.monotonic()
            async with page.expect_response(lambda r: "/documents/upload" in r.url and r.request.method == "POST") as pending:
                await page.get_by_role("button", name="Tải lên", exact=True).click()
            response = await pending.value
            uploaded = await response.json()
            RESULT["document_id"] = uploaded["document_id"]
            RESULT["checks"]["upload_accepted"] = response.status in (201, 202)
            await page.get_by_role("row").filter(has_text=title).filter(has_text="Sẵn sàng").wait_for(timeout=180000)
            RESULT["ingestion_wall_seconds"] = round(time.monotonic() - start, 2)
            RESULT["checks"]["document_ready"] = True
            await shot(page, "01-document-ready.png")
            stage = "configure_20"
            await page.get_by_role("button", name="Tạo đề thi", exact=True).click()
            await page.get_by_role("combobox").first.select_option(RESULT["document_id"])
            await page.get_by_role("spinbutton").fill("20")
            range_control = page.get_by_role("slider", name="Tỷ lệ Giỏi", exact=True)
            await range_control.focus()
            await range_control.press("ArrowRight")
            RESULT["checks"]["invalid_matrix_blocks_submit"] = await page.get_by_role("button", name="Tạo tác vụ sinh đề", exact=True).is_disabled()
            await range_control.press("ArrowLeft")
            await shot(page, "02-configure-20.png")
            stage = "generation"
            start = time.monotonic()
            async with page.expect_response(lambda r: r.url.endswith("/generation-jobs") and r.request.method == "POST") as pending:
                await page.get_by_role("button", name="Tạo tác vụ sinh đề", exact=True).click()
            response = await pending.value
            RESULT["submitted_config"] = response.request.post_data_json
            RESULT["checks"]["idempotency_header_present"] = bool(response.request.headers.get("idempotency-key"))
            job_data = await response.json()
            RESULT["job_id"] = job_data["job_id"]
            RESULT["checks"]["job_accepted"] = response.status == 202
            latest_marker, last_output, refreshed = None, 0, False
            while True:
                await page.wait_for_timeout(1000)
                elapsed = time.monotonic() - start
                if latest_job:
                    marker = (latest_job["status"], latest_job["progress_percent"], latest_job["valid_count"], latest_job["failed_count"])
                    if marker != latest_marker:
                        snapshot = {"elapsed_seconds": round(elapsed, 2), **{k: latest_job[k] for k in ("status", "progress_percent", "valid_count", "failed_count", "error_code")}}
                        RESULT["progress"].append(snapshot)
                        emit("progress", **snapshot)
                        latest_marker = marker
                        save()
                    if elapsed > 15 and not refreshed and latest_job["status"] == "RUNNING":
                        await page.reload(wait_until="networkidle")
                        await page.get_by_role("button", name="Tiến trình", exact=True).click()
                        await page.get_by_role("heading", name="Job #" + RESULT["job_id"][:8]).wait_for()
                        RESULT["checks"]["refresh_restores_same_job"] = True
                        refreshed = True
                    if latest_job["status"] in {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}:
                        break
                if elapsed - last_output >= 30:
                    emit("waiting", elapsed_seconds=round(elapsed, 1))
                    last_output = elapsed
                if elapsed > 1200:
                    RESULT["generation_timeout"] = True
                    await page.get_by_role("button", name="Hủy tác vụ", exact=True).click()
                    break
            RESULT["generation_wall_seconds"] = round(time.monotonic() - start, 2)
            RESULT["final_job"] = latest_job
            RESULT["checks"]["exactly_20_accepted"] = latest_job["valid_count"] == 20 and latest_job["status"] == "SUCCEEDED"
            await shot(page, "03-job-terminal.png")
            async with get_session_factory()() as db:
                dbjob = await db.get(GenerationJob, uuid.UUID(RESULT["job_id"]))
                RESULT["checkpoint"] = dbjob.checkpoint_json
                RESULT["provider_model"] = dbjob.provider_model
            save()
            if latest_job.get("exam_id"):
                stage = "exam_review"
                await page.get_by_role("button", name="Mở đề thi", exact=True).click()
                await page.locator(".exam-detail-head").wait_for()
                await page.wait_for_timeout(500)
                assert last_exam is not None
                (OUT / "exam.json").write_text(json.dumps(last_exam, ensure_ascii=False, indent=2), encoding="utf-8")
                RESULT["exam_id"] = last_exam["id"]
                questions = last_exam["questions"]
                RESULT["actual_question_count"] = len(questions)
                RESULT["checks"]["ui_count_matches_saved"] = await page.locator(".question-card").count() == len(questions) == latest_job["valid_count"]
                RESULT["checks"]["draft_export_hidden"] = await page.get_by_role("button", name="Tải đề thi PDF", exact=True).count() == 0 and await page.get_by_role("button", name="Tải đề thi DOCX", exact=True).count() == 0
                RESULT["checks"]["no_answer_or_json_export"] = await page.get_by_role("button", name="Tải đáp án").count() == 0 and await page.get_by_role("button", name="JSON").count() == 0
                RESULT["correct_position_counts"] = dict(Counter(a["option_order"] for q in questions for a in q["answers"] if a["is_correct"]))
                RESULT["checks"]["four_options_one_correct"] = bool(questions) and all(len(q["answers"]) == 4 and sum(a["is_correct"] is True for a in q["answers"]) == 1 for q in questions)
                RESULT["checks"]["closed_book_structure"] = bool(questions) and all(not closed_book_violation(q["stem"], [a["answer_text"] for a in q["answers"]]) for q in questions)
                bad_sources = []
                async with get_session_factory()() as db:
                    chunks = {str(c.id): c for c in (await db.execute(select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(RESULT["document_id"])))).scalars()}
                    RESULT["indexed_chunk_count"] = len(chunks)
                    for q in questions:
                        for source in q["sources"]:
                            chunk = chunks.get(source["chunk_id"])
                            if chunk is None or chunk.content[source["evidence_start"]:source["evidence_end"]] != source["evidence_quote"]:
                                bad_sources.append(q["order_index"])
                RESULT["checks"]["source_document_and_offsets_match"] = bool(questions) and all(q["sources"] for q in questions) and not bad_sources
                for detail in await page.locator(".source-details summary").all():
                    await detail.click()
                RESULT["checks"]["all_evidence_drawers_open"] = await page.locator(".source-details[open]").count() == len(questions)
                await shot(page, "04-exam-with-evidence.png")
                save()
                emit("awaiting_manual_review", evidence_dir=str(OUT), question_count=len(questions))
                stage = "await_manual_review"
                for _ in range(900):
                    if (OUT / "review.allow").exists() or (OUT / "review.skip").exists():
                        break
                    await page.wait_for_timeout(1000)
                if (OUT / "review.allow").exists() and questions:
                    stage = "review_and_download"
                    await page.get_by_role("button", name="Xác nhận duyệt đề", exact=True).click()
                    await page.get_by_role("button", name="Tải đề thi DOCX", exact=True).wait_for()
                    RESULT["checks"]["reviewed_exports_visible"] = True
                    for ext in ("docx", "pdf"):
                        async with page.expect_download() as pending:
                            await page.get_by_role("button", name="Tải đề thi " + ext.upper(), exact=True).click()
                        download = await pending.value
                        path = OUT / ("exam." + ext)
                        await download.save_as(str(path))
                        RESULT["checks"]["download_" + ext] = path.stat().st_size > 0
                    await shot(page, "05-reviewed-export.png")
                    stage = "edit_invalidates_review"
                    await page.get_by_role("button", name="Chỉnh sửa phần dẫn", exact=True).first.click()
                    area = page.locator("textarea").first
                    await area.fill((await area.input_value()) + " Chọn một đáp án đúng.")
                    await page.get_by_role("button", name="Lưu thay đổi", exact=True).click()
                    await page.get_by_role("button", name="Xác nhận duyệt đề", exact=True).wait_for()
                    RESULT["checks"]["edit_returns_draft"] = await page.get_by_role("button", name="Tải đề thi PDF", exact=True).count() == 0
                else:
                    RESULT["review_skipped"] = "Manual quality not approved; generated artifact kept DRAFT"
            RESULT["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
            RESULT["stage"] = "complete"
            save()
            emit("complete", evidence_dir=str(OUT), final_status=latest_job["status"], valid_count=latest_job["valid_count"])
        except Exception as exc:
            RESULT["stage"] = stage
            RESULT["failure_type"] = type(exc).__name__
            await shot(page, "failure.png")
            (OUT / "failure-ui.txt").write_text(await page.locator("body").inner_text(), encoding="utf-8")
            save()
            emit("failed", stage=stage, failure_type=type(exc).__name__, evidence_dir=str(OUT))
        finally:
            await browser.close()


asyncio.run(main())
