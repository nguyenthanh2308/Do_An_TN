"""The real runner must reuse a grounded rejected draft once, without extra phases."""
from collections import Counter
from datetime import datetime, timezone
import uuid

import pytest
from app.models.question import Question
from app.schemas.question import BatchGenerationOutput, GeneratedQuestion
from app.services import job_runner as runner
from app.services.verifier import EvidenceVerifier
from test_generation_parallelism import generation_job, STEMS, DistinctEmbeddings


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["recover", "repair_fails", "foreign_source", "cancel_repair"])
async def test_grounded_bloom_draft_is_repaired_once_before_source_rotation(monkeypatch, generation_job, scenario):
    job, chunks, rows = generation_job
    job.request_config["ability_distribution"] = {"kha": 100}
    attempts = Counter()
    calls = []
    planning = []
    original_plan = runner.LLMGenerator.plan_source_focus

    def plan(self, slots, *args, **kwargs):
        planning.append([s["slot_index"] for s in slots])
        return original_plan(self, slots, *args, **kwargs)

    async def generate(self, slots, repair_candidates=None, **_):
        (slot,) = slots
        index = slot["slot_index"]
        attempts[index] += 1
        drafts = repair_candidates or []
        calls.append((index, drafts))
        self.last_provider_call_count = 1
        self.last_provider_events = [{"provider": "apivn", "http_status": 200, "request_latency_ms": 1}]
        self.last_semantic_rejections = []
        self.last_diagnostics = []
        chunk = chunks[index - 1]
        question = GeneratedQuestion(
            slot_index=index, question_type="TRUE_FALSE", ability_level="kha", bloom_level="Apply",
            stem=chunk.content, answer_text="TRUE", explanation="Suy ra từ quy tắc và dữ kiện đã cho.",
            sources=[{"chunk_id": chunk.id, "evidence_start": 0, "evidence_end": len(chunk.content), "evidence_quote": chunk.content}],
        )
        reject = index == 1 and (attempts[index] == 1 or scenario == "repair_fails" or scenario == "recover" and not drafts)
        if reject:
            raw = question.model_dump(mode="json")
            if scenario == "foreign_source":
                raw["sources"][0]["chunk_id"] = str(uuid.UUID(int=999))
            self.last_semantic_rejections = [{
                "trace_id": "trace-slot-1", "slot_index": 1, "code": "SEMANTIC_BLOOM_MISMATCH",
                "actual_bloom": "Remember", "question": raw,
                "verdict": {"actual_bloom": "Remember", "grounded": True,
                            "self_contained": True, "citations_relevant": True},
            }]
            self.last_diagnostics = [{"code": "SEMANTIC_BLOOM_MISMATCH", "slot_index": 1}]
            return BatchGenerationOutput(questions=[])
        if scenario == "cancel_repair" and drafts:
            job.cancel_requested_at = datetime.now(timezone.utc)
        return BatchGenerationOutput(questions=[question])

    monkeypatch.setattr(runner.LLMGenerator, "plan_source_focus", plan)
    monkeypatch.setattr(runner.LLMGenerator, "generate_questions", generate)
    await runner._execute_generation_job(job.id, job.owner_id,
        custom_verifier=EvidenceVerifier(client_ai=DistinctEmbeddings()))

    repair_calls = [(index, drafts) for index, drafts in calls if drafts]
    if scenario == "foreign_source":
        assert not repair_calls
        assert job.status == "SUCCEEDED"
    else:
        assert len(repair_calls) == 1
        assert repair_calls[0][0] == 1
        assert repair_calls[0][1][0]["trace_id"] == "trace-slot-1"
        audit = job.checkpoint_json["candidate_rejections"]
        assert len(audit) == 1 and audit[0]["trace_id"] == "trace-slot-1"
        if scenario == "recover":
            assert job.status == "SUCCEEDED" and job.valid_count == 3
            assert len(calls) == job.attempt_count == 4
            assert planning == [[1, 2, 3]]
        elif scenario == "cancel_repair":
            assert job.status == "CANCELLED" and job.valid_count == 2
            assert job.checkpoint_json["targeted_repair_slot_indices"] == [1]
            assert job.checkpoint_json["accepted_slot_indices"] == [2, 3]
            assert [question.stem for question in rows[Question]] == [STEMS[1], STEMS[2]]
            assert len(calls) == job.attempt_count == 4
            assert attempts[1] == 2
        else:
            assert job.status == "PARTIAL_FAILED" and job.valid_count == 2
            assert attempts[1] > 2
            assert planning[-1] == [1]
    assert len(rows[Question]) == job.valid_count
