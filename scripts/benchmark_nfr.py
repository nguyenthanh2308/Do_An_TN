"""Phase 7 NFR sampler. Never prints credentials or provider responses.

Environment: BENCH_EMAIL, BENCH_PASSWORD. This tool never changes billing or
selects a different model. Each generation sample consumes real Free Tier quota.
"""

import argparse
import asyncio
from datetime import datetime, timezone
from importlib.metadata import version
import json
import math
import os
import sys
import time
import uuid
from pathlib import Path

import httpx


TERMINAL = {"SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower), 2)


def summarize(samples: list[dict]) -> dict:
    durations = [sample["duration_ms"] for sample in samples if sample.get("duration_ms") is not None]
    return {
        "n": len(samples),
        "terminal_or_http_errors": sum(not sample["ok"] for sample in samples),
        "http_429": sum(sample.get("http_status") == 429 for sample in samples),
        "p50_ms": percentile(durations, 0.50),
        "p90_ms": percentile(durations, 0.90),
        "p95_ms": percentile(durations, 0.95),
        "error_rate": round(sum(not sample["ok"] for sample in samples) / len(samples), 4) if samples else None,
        "samples": samples,
    }


async def authenticate(client: httpx.AsyncClient) -> str:
    email, password = os.getenv("BENCH_EMAIL"), os.getenv("BENCH_PASSWORD")
    if not email or not password:
        raise RuntimeError("Set BENCH_EMAIL and BENCH_PASSWORD; do not put credentials in arguments")
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    client.headers["Authorization"] = "Bearer " + response.json()["access_token"]
    return response.json()["user_id"]


async def retrieval(document_id: str, owner_id: str, count: int) -> list[dict]:
    """Measure the complete BroadRetriever call, including query embedding."""
    backend = Path(__file__).resolve().parents[1] / "backend"
    sys.path.insert(0, str(backend))
    os.chdir(backend)  # Resolve existing .env and local Chroma directory as the API does.
    from app.core.database import get_session_factory
    from app.services.ai_client import ai_client
    from app.services.rag.retriever import BroadRetriever

    class TimedAIClient:
        def __init__(self):
            self.embedding_ms = 0.0
            self.calls = 0

        async def get_embedding(self, query: str):
            started = time.perf_counter()
            try:
                return await ai_client.get_embedding(query)
            finally:
                self.embedding_ms += (time.perf_counter() - started) * 1000
                self.calls += 1

    timed_ai = TimedAIClient()
    retriever = BroadRetriever(client_ai=timed_ai)
    result = []
    for _ in range(count):
        timed_ai.embedding_ms = 0.0
        timed_ai.calls = 0
        started = time.perf_counter()
        try:
            async with get_session_factory()() as db:
                candidates = await retriever.retrieve_broad_context(uuid.UUID(document_id), uuid.UUID(owner_id), db)
            result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                           "embedding_query_ms": round(timed_ai.embedding_ms, 2),
                           "query_count": timed_ai.calls, "candidate_count": len(candidates), "ok": True})
        except Exception as exc:
            result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                           "embedding_query_ms": round(timed_ai.embedding_ms, 2),
                           "query_count": timed_ai.calls, "error_type": type(exc).__name__, "ok": False})
    return result


async def crud(client: httpx.AsyncClient, count: int) -> list[dict]:
    result = []
    for _ in range(count):
        started = time.perf_counter()
        try:
            response = await client.get("/api/v1/documents?page=1&page_size=20")
            result.append({"duration_ms": round((time.perf_counter() - started) * 1000, 2),
                           "http_status": response.status_code, "ok": response.status_code == 200})
        except httpx.HTTPError:
            result.append({"duration_ms": round((time.perf_counter() - started) * 1000, 2),
                           "http_status": None, "ok": False})
    return result


async def jobs(client: httpx.AsyncClient, document_id: str, count: int,
               questions: int, poll_seconds: float, timeout_seconds: float) -> list[dict]:
    result = []
    for _ in range(count):
        payload = {"document_id": document_id, "question_count": questions,
                   "ability_distribution": {"trung_binh": 40, "kha": 40, "gioi": 20},
                   "question_types": ["MCQ", "TRUE_FALSE", "FILL_BLANK", "ESSAY"], "language": "vi"}
        started = time.perf_counter()  # Accepted POST through terminal, including queue, quota and retry.
        try:
            response = await client.post("/api/v1/generation-jobs", json=payload,
                                         headers={"Idempotency-Key": str(uuid.uuid4())})
            if response.status_code != 202:
                result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                               "http_status": response.status_code, "ok": False})
                continue
            job_id = response.json()["job_id"]
            while time.perf_counter() - started < timeout_seconds:
                await asyncio.sleep(poll_seconds)
                status_response = await client.get(f"/api/v1/generation-jobs/{job_id}")
                if status_response.status_code == 429:
                    try:
                        await asyncio.sleep(min(float(status_response.headers.get("Retry-After", "3")), 60))
                    except ValueError:
                        await asyncio.sleep(3)
                    continue
                if status_response.status_code != 200:
                    result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                                   "http_status": status_response.status_code, "ok": False})
                    break
                job = status_response.json()
                if job["status"] in TERMINAL:
                    result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                                   "http_status": 200, "status": job["status"],
                                   "valid_count": job["valid_count"], "failed_count": job["failed_count"],
                                   "error_code": job.get("error_code"), "ok": job["status"] == "SUCCEEDED"})
                    break
            else:
                result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                               "http_status": None, "status": "TIMEOUT", "ok": False})
        except (httpx.HTTPError, KeyError):
            result.append({"duration_ms": round((time.perf_counter()-started)*1000, 2),
                           "http_status": None, "ok": False})
    return result


async def index_files(client: httpx.AsyncClient, files: list[Path],
                      poll_seconds: float, timeout_seconds: float) -> list[dict]:
    result = []
    for file in files:
        started = time.perf_counter()
        try:
            with file.open("rb") as stream:
                response = await client.post("/api/v1/documents/upload", data={"title": file.stem},
                                             files={"file": (file.name, stream)})
            if response.status_code != 202:
                result.append({"file": file.name, "duration_ms": round((time.perf_counter()-started)*1000, 2),
                               "http_status": response.status_code, "ok": False})
                continue
            document_id = response.json()["document_id"]
            while time.perf_counter() - started < timeout_seconds:
                await asyncio.sleep(poll_seconds)
                current = await client.get(f"/api/v1/documents/{document_id}")
                if current.status_code == 429:
                    await asyncio.sleep(min(float(current.headers.get("Retry-After", "3")), 60))
                    continue
                if current.status_code != 200:
                    result.append({"file": file.name, "duration_ms": round((time.perf_counter()-started)*1000, 2),
                                   "http_status": current.status_code, "ok": False})
                    break
                status = current.json()["status"]
                if status != "PROCESSING":
                    result.append({"file": file.name, "duration_ms": round((time.perf_counter()-started)*1000, 2),
                                   "http_status": 200, "status": status, "ok": status == "READY"})
                    break
            else:
                result.append({"file": file.name, "duration_ms": round((time.perf_counter()-started)*1000, 2),
                               "http_status": None, "status": "TIMEOUT", "ok": False})
        except (httpx.HTTPError, OSError, KeyError, ValueError):
            result.append({"file": file.name, "duration_ms": round((time.perf_counter()-started)*1000, 2),
                           "http_status": None, "ok": False})
    return result


async def main() -> None:
    parser = argparse.ArgumentParser(description="Measure observed NFR samples; no provider model switch")
    parser.add_argument("--mode", choices=["crud", "generation", "index", "retrieval"], required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--document-id")
    parser.add_argument("--owner-id", help="Required for direct retrieval measurement")
    parser.add_argument("--questions", type=int, default=20)
    parser.add_argument("--index-files", nargs="*", type=Path, default=[])
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    if args.count < 1 or args.count > 500:
        parser.error("count must be 1..500")
    if args.mode == "generation" and (not args.document_id or args.questions < 1 or args.questions > 50):
        parser.error("generation requires --document-id and --questions 1..50")
    if args.mode == "retrieval" and (not args.document_id or not args.owner_id):
        parser.error("retrieval requires --document-id and --owner-id")
    if args.mode == "index" and (not args.index_files or len(args.index_files) != args.count):
        parser.error("index requires exactly --count distinct --index-files")
    if args.output.exists():
        parser.error("output already exists; measurements are append-only")
    if args.mode == "retrieval":
        samples = await retrieval(args.document_id, args.owner_id, args.count)
    else:
        async with httpx.AsyncClient(base_url=args.base_url, timeout=30) as client:
            await authenticate(client)
            if args.mode == "crud":
                samples = await crud(client, args.count)
            elif args.mode == "generation":
                samples = await jobs(client, args.document_id, args.count, args.questions,
                                     args.poll_seconds, args.timeout_seconds)
            else:
                samples = await index_files(client, args.index_files,
                                            args.poll_seconds, args.timeout_seconds)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.core.config import settings
    report = {"mode": args.mode, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
              "generation_model_id": settings.GEMINI_GENERATION_MODEL,
              "embedding_model_id": settings.GEMINI_EMBEDDING_MODEL,
              "provider_adapter": "HTTP REST via httpx", "httpx_version": version("httpx"),
              "requested_count": args.count, "question_count": args.questions if args.mode == "generation" else None,
              "document_id": args.document_id if args.mode in ("generation", "retrieval") else None,
              "metrics": summarize(samples)}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"mode": args.mode, "n": len(samples), "p95_ms": report["metrics"]["p95_ms"],
                      "error_rate": report["metrics"]["error_rate"], "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
