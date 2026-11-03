"""Fast reproduction of excessive sequential Kiro calls for a 20-question exam."""
import asyncio
import json
import uuid

import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.services.generation_fallback import groq_generate
from app.services.llm_generator import LLMGenerator


@pytest.mark.asyncio
async def test_twenty_valid_slots_need_at_most_five_router_calls(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    content = "Hệ điều hành quản lý tiến trình và bộ nhớ để chương trình ứng dụng hoạt động."
    chunk = DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0, content=content,
        token_count=40, char_start=0, char_end=len(content), content_sha256="throughput",
        vector_id=str(uuid.uuid4()), embedding_model="unit", embedding_dimension=768,
    )
    slots = [{"slot_index": index, "question_type": "MCQ", "ability_level": "trung_binh",
              "allowed_bloom_levels": ["Remember"], "preferred_evidence_ids": ["C1S1"]}
             for index in range(1, 21)]
    generator = LLMGenerator(api_key="unit")

    def validate(_output, requested, _catalog):
        questions = []
        for slot in requested:
            question = generator._generate_mock_questions([slot], [chunk]).questions[0]
            question.slot_index = slot["slot_index"]
            questions.append(question)
        return questions

    monkeypatch.setattr(generator, "_validate_partial_output", validate)
    calls = []

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            calls.append(url)
            await asyncio.sleep(0)

            class Response:
                status_code = 200
                headers = {}

                def json(self):
                    return {"choices": [{"finish_reason": "stop", "message": {
                        "content": __import__("json").dumps({"questions": []})}}]}

            return Response()

    from app.services import generation_fallback
    monkeypatch.setattr(generation_fallback.httpx, "AsyncClient", Client)
    result = await groq_generate(generator, slots, [chunk], "vi", [], "ninerouter")
    assert len(result.questions) == 20
    assert len(calls) <= 5, f"20 valid slots made {len(calls)} sequential provider requests"
