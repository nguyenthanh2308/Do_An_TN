"""Exercise multi-document generation through the real UI with isolated QA data.

Prepare without service/model calls:
    python scripts/qa_multi_document_generation.py --prepare-only --files lesson-a.txt lesson-b.txt

--configure-only creates a fresh QA teacher, uploads the selected files, verifies all
UI configurations, and creates no generation jobs. --run submits sequential
10/20-question THEORY mixed and BALANCED MCQ jobs by default. All exams remain
DRAFT. Existing users, source files, documents, exams and provider settings are
not changed or deleted. Auth payloads, storage, HAR and traces are not saved.
--source-document-ids accepts 2..20 READY documents of one owner and copies their
unchanged files/titles into the new QA account. --paired pairs counts/profiles.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import uuid

from qa_theory_generation import ROOT, TheoryProbe, chunk_rows, source_policy_evidence, dump, emit


class MultiDocumentProbe(TheoryProbe):
    def __init__(self, args):
        if not args.output:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
            args.output = str(ROOT / "Document" / "evidence" / ("multi-document-generation-" + stamp))
        super().__init__(args)
        self.result["scenario"] = "multiple_selected_documents"
        self.result["cache_policy"] = "Existing embedding cache retained; isolated QA documents reused across sequential cases"
        self.extra_required_checks = {
            "exam_selected_documents_exact", "authoritative_source_names",
            "no_unselected_or_foreign_sources", "ui_citation_names_match_api",
        }
        self.qa_document_ids = []
        self.selected_qa_documents = {}

    async def snapshot(self):
        # Source-ID mode uses SELECT only; both modes create no accounts/jobs.
        original_sources = []
        if self.args.source_document_ids:
            from sqlalchemy import select
            from app.core.database import get_session_factory
            from app.models import Document, DocumentChunk
            requested = [uuid.UUID(value) for value in self.args.source_document_ids]
            async with get_session_factory()() as db:
                docs = (await db.execute(select(Document).where(Document.id.in_(requested),
                    Document.status == "READY", Document.deleted_at.is_(None)))).scalars().all()
                if len(docs) != len(requested) or len({doc.owner_id for doc in docs}) != 1:
                    raise ValueError("SOURCE_DOCUMENTS_MUST_BE_READY_AND_SAME_OWNER")
                by_id = {doc.id: doc for doc in docs}
                for source_id in requested:
                    doc = by_id[source_id]
                    chunks = (await db.execute(select(DocumentChunk).where(
                        DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_index))).scalars().all()
                    path = Path(doc.file_path)
                    if not path.is_absolute():
                        path = ROOT / "backend" / path
                    original_sources.append({"document_id": str(doc.id), "title": doc.title,
                        "path": path, "expected_sha256": doc.content_sha256, "expected_chunks": chunk_rows(chunks)})
                    dump(self.out / ("baseline-source-chunks-" + str(doc.id) + ".json"), chunk_rows(chunks))
                    dump(self.out / ("baseline-source-policy-" + str(doc.id) + ".json"), source_policy_evidence(chunks))
            files = [item["path"] for item in original_sources]
            titles = [item["title"] for item in original_sources]
        else:
            files = [Path(name).resolve() for name in self.args.files]
            titles = self.args.titles or [path.stem for path in files]
        if len(set(files)) != len(files) or any(not path.is_file() for path in files):
            raise ValueError("DISTINCT_EXISTING_FILES_REQUIRED")
        if any(path.suffix.lower() not in {".pdf", ".docx", ".txt"} for path in files):
            raise ValueError("UNSUPPORTED_QA_SOURCE_FILE")
        if any(not 0 < path.stat().st_size <= 20 * 1024 * 1024 for path in files):
            raise ValueError("QA_SOURCE_FILE_SIZE_INVALID")
        hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
        if len(set(hashes)) != len(files):
            raise ValueError("QA_SOURCE_CONTENT_MUST_DIFFER")
        if len(set(titles)) != len(files) or any(not title.strip() for title in titles):
            raise ValueError("QA_SOURCE_TITLES_MUST_DIFFER")
        if original_sources and any(item["expected_sha256"] != digest for item, digest in zip(original_sources, hashes)):
            raise ValueError("ORIGINAL_SOURCE_FILE_HASH_MISMATCH")
        self.fixtures = [{"path": path, "title": title if original_sources else "QA Multi - " + title + " - " + self.run_id,
                          "sha256": digest, "size_bytes": path.stat().st_size,
                          "expected_chunks": original_sources[index]["expected_chunks"] if original_sources else None}
                         for index, (path, title, digest) in enumerate(zip(files, titles, hashes))]
        self.result["input_files"] = [{"filename": item["path"].name, "title": item["title"],
                                       "sha256": item["sha256"], "size_bytes": item["size_bytes"]}
                                      for item in self.fixtures]
        self.cases = []
        pairs = list(zip(self.args.counts, self.args.profiles)) if self.args.paired else [
            (count, profile) for count in self.args.counts for profile in self.args.profiles]
        for count, profile in pairs:
            name, kinds = ("theory-mixed", ["MCQ", "TRUE_FALSE"]) if profile == "THEORY" else ("balanced-mcq", ["MCQ"])
            self.cases.append({"case_name": f"{name}-{count}", "baseline_job_id": None,
                               "config": {"question_count": count, "ability_distribution": {
                                   "trung_binh": 20, "kha": 60, "gioi": 20},
                                   "question_types": kinds, "exam_profile": profile, "language": "vi"}})
        dump(self.out / "cases.json", self.cases)
        self.result["prepared_without_generation"] = True
        self.result["source_document_ids"] = self.args.source_document_ids or []
        self.save()
        emit("multi_document_prepared", evidence_dir=str(self.out), source_count=len(self.fixtures),
             case_count=len(self.cases), counts=self.args.counts)

    async def prepare_sources(self):
        chunks = {}
        for fixture in self.fixtures:
            await self.upload_source(fixture["path"], fixture["title"], fixture["expected_chunks"])
            self.qa_document_ids.append(self.qa_document_id)
            self.selected_qa_documents[self.qa_document_id] = fixture["title"]
            chunks.update(self.chunks)
        self.qa_document_ids.sort()
        self.qa_document_id = self.qa_document_ids[0]
        self.chunks = chunks
        self.result["selected_qa_documents"] = self.selected_qa_documents
        self.result["selected_document_ids"] = self.qa_document_ids
        self.save()

    def case_source_selection(self):
        return {"document_ids": self.qa_document_ids}

    async def inspect_exam(self):
        from sqlalchemy import select
        from app.core.database import get_session_factory
        from app.models import Document, DocumentChunk
        await super().inspect_exam()
        import json
        exam = json.loads((self.run_dir / "exam.json").read_text(encoding="utf-8"))
        checks = self.current["checks"]
        selected = set(self.qa_document_ids)
        selected_rows = exam.get("selected_documents", [])
        checks["exam_selected_documents_exact"] = (
            len(exam.get("document_ids", [])) == len(selected) and set(exam.get("document_ids", [])) == selected
            and len(selected_rows) == len(selected)
            and {row["id"]: row["title"] for row in selected_rows} == self.selected_qa_documents)
        questions = exam["questions"]
        sources = [source for question in questions for source in question["sources"]]
        cited_chunks = {source["chunk_id"] for source in sources}
        checks["authoritative_source_names"] = bool(sources) and all(
            source.get("document_id") in selected
            and source.get("document_title") == self.selected_qa_documents[source["document_id"]]
            and self.chunks.get(source["chunk_id"], {}).get("document_id") == source["document_id"]
            for source in sources)
        self.current["document_source_counts"] = dict(Counter(source.get("document_id", "MISSING") for source in sources))
        self.current["document_question_counts"] = dict(Counter(
            document_id for question in questions for document_id in {
                source.get("document_id", "MISSING") for source in question["sources"]}))
        checks["each_selected_document_cited"] = set(self.current["document_question_counts"]) == selected
        self.current["selected_document_ids"] = sorted(selected)
        self.current["used_document_ids"] = sorted(self.current["document_question_counts"])
        self.current["uncited_document_ids"] = sorted(selected - set(self.current["document_question_counts"]))
        async with get_session_factory()() as db:
            rows = (await db.execute(select(DocumentChunk.id, DocumentChunk.document_id, Document.owner_id)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(DocumentChunk.id.in_([uuid.UUID(value) for value in cited_chunks])))).all()
        checks["no_unselected_or_foreign_sources"] = bool(sources) and len(rows) == len(cited_chunks) and all(
            str(document_id) in selected and owner_id == self.qa_teacher_id for _, document_id, owner_id in rows)
        # Selected and cited sources are distinct: an unused selected source
        # has no citation card. Check every actual card against API provenance,
        # including counts, without treating coverage as a display failure.
        ui_sources = await self.page.locator(".source-item").evaluate_all(
            "nodes => nodes.map(node => ({document_id: node.dataset.documentId, "
            "title: node.querySelector('strong')?.textContent || ''}))")
        checks["ui_citation_names_match_api"] = bool(sources) and (
            Counter(row.get("document_id") for row in ui_sources)
            == Counter(source.get("document_id") for source in sources)
            and all(row.get("document_id") in self.selected_qa_documents
                    and self.selected_qa_documents[row["document_id"]] in row["title"]
                    for row in ui_sources))
        self.current["unselected_or_foreign_chunk_ids"] = sorted(cited_chunks - set(self.chunks))
        self.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare-only", action="store_true", help="Validate inputs and save manifest; source IDs use read-only DB queries, no model calls")
    mode.add_argument("--configure-only", action="store_true", help="Upload isolated QA copies and verify UI fields without generation")
    mode.add_argument("--run", action="store_true", help="Generate only after backend multi-document migration/server are ready")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--files", nargs="+", help="2..20 local teaching files")
    sources.add_argument("--source-document-ids", nargs="+", help="2..20 READY documents of one owner; upload unchanged bytes/title into fresh QA ownership")
    parser.add_argument("--titles", nargs="+")
    parser.add_argument("--counts", nargs="+", type=int, default=[10, 20])
    parser.add_argument("--profiles", nargs="+", choices=("THEORY", "BALANCED"), default=["THEORY", "BALANCED"])
    parser.add_argument("--paired", action="store_true", help="Pair counts with profiles in order instead of taking their Cartesian product")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-job-seconds", type=int, default=720)
    parser.add_argument("--max-ingestion-seconds", type=int, default=900)
    parser.add_argument("--frontend-url", default="http://localhost:3000")
    parser.add_argument("--output")
    args = parser.parse_args()
    args.control_fixture = None
    inputs = args.files or args.source_document_ids
    if not 2 <= len(inputs) <= 20 or len(set(inputs)) != len(inputs):
        parser.error("choose 2..20 distinct files or source document IDs")
    if args.titles and (args.source_document_ids or len(args.titles) != len(args.files)):
        parser.error("--titles requires one title per --files input; source-ID mode preserves original titles")
    if len(set(args.profiles)) != len(args.profiles) or (args.paired and len(args.counts) != len(args.profiles)):
        parser.error("profiles must be distinct; --paired requires equal count/profile lengths")
    if (not args.counts or len(set(args.counts)) != len(args.counts) or any(not 1 <= count <= 50 for count in args.counts)
            or not 1 <= args.repeats <= 5 or min(args.max_job_seconds, args.max_ingestion_seconds) < 30):
        parser.error("counts must be distinct 1..50, repeats 1..5, deadlines >=30 seconds")
    try:
        return asyncio.run(MultiDocumentProbe(args).execute())
    except Exception as error:
        emit("failed", stage="prepare", failure_type=type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
