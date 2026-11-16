import asyncio
import json
import time
import uuid
import traceback
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import get_session_factory
from app.models.document import Document
from app.models.document_association import JobDocument
from app.models.job import GenerationJob
from app.models.question import Question
from app.models.exam import Exam
from app.schemas.job import canonical_generation_config
from app.services.job_runner import compute_request_hash, _execute_generation_job
from sqlalchemy import select

DOC_ID = uuid.UUID("8fe82385-7e46-4146-b124-cc4f4ff74c9d")
OWNER_ID = uuid.UUID("b6e38cf2-c94a-48c5-ae2b-7d6411f8ea40")

async def main():
    print(f"Starting test generation for document: {DOC_ID}")
    print(f"Primary Provider: {settings.GENERATION_PRIMARY_PROVIDER}")
    print(f"Review Provider: {settings.GENERATION_REVIEW_PROVIDER}")
    print(f"Claim Review Enabled: {settings.GENERATION_CLAIM_REVIEW_ENABLED}")

    config = canonical_generation_config({
        "document_id": str(DOC_ID),
        "document_ids": [str(DOC_ID)],
        "question_count": 10,
        "ability_distribution": {"trung_binh": 40, "kha": 40, "gioi": 20},
        "question_types": ["MCQ"],
        "exam_profile": "THEORY",
        "language": "vi",
    })

    job_id = uuid.uuid4()
    request_hash = compute_request_hash(config)

    async with get_session_factory()() as db:
        job = GenerationJob(
            id=job_id,
            owner_id=OWNER_ID,
            document_id=DOC_ID,
            idempotency_key=str(uuid.uuid4()),
            requested_count=10,
            provider_model=settings.APIVN_GENERATION_MODEL if settings.GENERATION_PRIMARY_PROVIDER == "apivn" else settings.GEMINI_GENERATION_MODEL,
            request_config=config,
            request_hash=request_hash,
            status="QUEUED",
        )
        db.add(job)
        job_doc = JobDocument(job_id=job_id, document_id=DOC_ID)
        db.add(job_doc)
        await db.commit()

    print(f"Job created: {job_id}. Running execution...")
    start_time = time.monotonic()
    try:
        await _execute_generation_job(job_id, OWNER_ID)
    except Exception:
        traceback.print_exc()
    elapsed = time.monotonic() - start_time
    print(f"Execution finished in {elapsed:.2f} seconds.")

    async with get_session_factory()() as db:
        final_job = (await db.execute(select(GenerationJob).where(GenerationJob.id == job_id))).scalar_one()

        print(f"\nFinal Job Status: {final_job.status}")
        print(f"Valid count: {final_job.valid_count} / {final_job.requested_count}")
        print(f"Failed count: {final_job.failed_count}")
        print(f"Error Code: {final_job.error_code}")
        print(f"Error Message: {final_job.error_message}")

        checkpoint = final_job.checkpoint_json or {}
        print("\nCheckpoint summary:")
        print("Rejections:", json.dumps(checkpoint.get("rejection_counts", {}), ensure_ascii=False, indent=2))
        
        events = checkpoint.get("provider_events", [])
        print(f"Total provider events: {len(events)}")
        total_pacing_wait = sum(e.get("quota_wait_ms", 0) for e in events) / 1000
        total_latency = sum(e.get("request_latency_ms", 0) for e in events) / 1000
        print(f"Total request latency: {total_latency:.2f}s, Total pacing wait: {total_pacing_wait:.2f}s")

        exam_id = checkpoint.get("exam_id")
        if exam_id:
            from app.models.answer import Answer
            questions = (await db.execute(select(Question).where(Question.exam_id == uuid.UUID(exam_id)).order_by(Question.order_index))).scalars().all()
            print(f"\nGenerated Questions ({len(questions)}):")
            for i, q in enumerate(questions, 1):
                answers = (await db.execute(select(Answer).where(Answer.question_id == q.id).order_by(Answer.option_order))).scalars().all()
                print(f"\n--- Question {i} [{q.ability_level} | Bloom: {q.bloom_level}] ---")
                print(f"Stem: {q.stem}")
                correct_ans = None
                for a in answers:
                    flag = "[x]" if a.is_correct else "[ ]"
                    print(f"  {flag} {a.answer_text}")
                    if a.is_correct:
                        correct_ans = a
                if correct_ans and correct_ans.explanation:
                    print(f"Explanation: {correct_ans.explanation}")
                from app.models.question_source import QuestionSource
                sources = (await db.execute(select(QuestionSource).where(QuestionSource.question_id == q.id))).scalars().all()
                print(f"Sources ({len(sources)}):")
                for s in sources:
                    print(f"  - Quote: {s.evidence_quote[:100]}... (start={s.evidence_start}, end={s.evidence_end})")

if __name__ == "__main__":
    asyncio.run(main())
