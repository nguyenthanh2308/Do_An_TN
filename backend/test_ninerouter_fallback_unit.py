"""Provider routing tests isolated from the persistent PostgreSQL test database."""
import asyncio
import importlib
import json
import uuid

import httpx
import pytest

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.schemas.question import BatchGenerationOutput
from app.services.llm_generator import GenerationError, LLMGenerator, QuotaExhaustedError


fallback = importlib.import_module("app.services.generation_fallback")


def test_kiro_repair_payload_includes_actionable_feedback():
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unit")
    catalog = generator._build_evidence_catalog([chunk])
    payload, _, _ = fallback.compact_payload(
        generator, [slot], catalog, [], "ninerouter",
        [{"slot_index": 1, "instruction": "Do not state the correct conclusion in the stem."}])
    assert "Do not state the correct conclusion in the stem." in payload["messages"][1]["content"]


def sample():
    content = "Kiểm thử đơn vị xác minh một thành phần. Kiểm thử tích hợp xác minh tương tác."
    chunk = DocumentChunk(
        id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0, content=content,
        token_count=35, char_start=0, char_end=len(content), content_sha256="unit",
        vector_id=str(uuid.uuid4()), embedding_model="unit", embedding_dimension=768,
    )
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "trung_binh",
            "allowed_bloom_levels": ["Remember"], "preferred_evidence_ids": ["C1S1"]}
    return slot, chunk


@pytest.fixture(autouse=True)
def provider_settings(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_QUOTA_PACING_ENABLED", False)
    monkeypatch.setattr(settings, "GENERATION_FALLBACK_ENABLED", True)
    monkeypatch.setattr(settings, "NINEROUTER_FALLBACK_ENABLED", True)
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "NINEROUTER_API_KEY", "unit-router-key")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    fallback.BUDGETS.clear()
    fallback.COOLDOWNS.clear()


@pytest.mark.asyncio
async def test_kiro_route_uses_local_endpoint_and_records_provenance(monkeypatch):
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unused")
    generator.api_key = ""
    question = generator._generate_mock_questions([slot], [chunk]).model_dump(mode="json")["questions"][0]
    question["slot_index"] = 1
    requests = []

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            requests.append((url, json, headers))
            event_json = __import__("json")
            stream = "\n\n".join([
                "data: " + event_json.dumps({"choices": [{"delta": {"content": "```json\n" + event_json.dumps({"questions": [question]})}, "finish_reason": None}]}),
                "data: " + event_json.dumps({"choices": [{"delta": {"content": "\n```"}, "finish_reason": "stop"}],
                                               "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}}),
                "data: [DONE]",
            ])

            class Response:
                status_code = 200
                headers = {"content-type": "text/event-stream"}
                text = stream
                content = stream.encode("utf-8")

                def json(self):
                    raise ValueError("SSE is not a JSON document")

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    result = await generator.generate_questions([slot], [chunk])
    assert len(result.questions) == 1
    assert requests[0][0] == fallback.NINEROUTER_URL
    assert requests[0][1]["model"] == "kr/claude-sonnet-4.5"
    assert generator.last_question_provenance == [
        {"slot_index": 1, "provider": "ninerouter", "model": "kr/claude-sonnet-4.5"}]
    assert generator.last_provider_events[0]["total_tokens"] == 150
    assert "unit-router-key" not in json.dumps(generator.last_provider_events)


@pytest.mark.asyncio
async def test_groq_unavailable_then_kiro_receives_pending_slot(monkeypatch):
    slot, chunk = sample()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-groq-key")
    generator = LLMGenerator(api_key="unused")
    generator.api_key = ""
    question = generator._generate_mock_questions([slot], [chunk]).model_dump(mode="json")["questions"][0]
    question["slot_index"] = 1
    requests = []

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            requests.append(url)

            class Response:
                status_code = 401 if url == fallback.GROQ_URL else 200
                headers = {}

                def json(self):
                    if self.status_code == 401:
                        return {"error": {"message": "unavailable"}}
                    return {"choices": [{"finish_reason": "stop", "message": {
                        "content": __import__("json").dumps({"questions": [question]})}}]}

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    result = await generator.generate_questions([slot], [chunk])
    assert len(result.questions) == 1
    assert requests == [fallback.GROQ_URL, fallback.NINEROUTER_URL]
    assert generator.last_question_provenance[0]["provider"] == "ninerouter"


@pytest.mark.asyncio
async def test_kiro_unknown_evidence_is_rejected(monkeypatch):
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unused")
    generator.api_key = ""
    question = generator._generate_mock_questions([slot], [chunk]).model_dump(mode="json")["questions"][0]
    question["slot_index"] = 1
    question["sources"] = [{"evidence_id": "NOT_IN_CONTEXT"}]

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            class Response:
                status_code = 200
                headers = {}

                def json(self):
                    return {"choices": [{"finish_reason": "stop", "message": {
                        "content": __import__("json").dumps({"questions": [question]})}}]}

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    with pytest.raises(GenerationError) as error:
        await generator.generate_questions([slot], [chunk])
    assert error.value.code == "INVALID_GENERATION_JSON"
    assert any(item["code"] == "UNKNOWN_EVIDENCE_ID" for item in generator.last_diagnostics)


@pytest.mark.asyncio
async def test_kiro_offline_fails_without_long_retry(monkeypatch):
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unused")
    generator.api_key = ""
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
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    with pytest.raises(GenerationError) as error:
        await generator.generate_questions([slot], [chunk])
    assert error.value.code == "PROVIDER_UNAVAILABLE"
    assert calls == [fallback.NINEROUTER_URL]


@pytest.mark.asyncio
async def test_kiro_primary_runs_before_available_gemini(monkeypatch):
    slot, chunk = sample()
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "ninerouter")
    generator = LLMGenerator(api_key="unit-gemini-key")
    question = generator._generate_mock_questions([slot], [chunk]).model_dump(mode="json")["questions"][0]
    question["slot_index"] = 1

    async def unexpected_gemini(*_):
        raise AssertionError("Gemini was called before Kiro")

    monkeypatch.setattr(generator, "_call_gemini_api_with_retry", unexpected_gemini)

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            assert url == fallback.NINEROUTER_URL

            class Response:
                status_code = 200
                headers = {}

                def json(self):
                    return {"choices": [{"finish_reason": "stop", "message": {
                        "content": __import__("json").dumps({"questions": [question]})}}]}

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    result = await generator.generate_questions([slot], [chunk])
    assert len(result.questions) == 1
    assert generator.last_question_provenance[0]["provider"] == "ninerouter"


@pytest.mark.asyncio
async def test_kiro_primary_offline_falls_back_to_gemini(monkeypatch):
    slot, chunk = sample()
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "ninerouter")
    generator = LLMGenerator(api_key="unit-gemini-key")
    question = generator._generate_mock_questions([slot], [chunk]).questions[0]
    question.slot_index = 1
    calls = []

    async def gemini(*_):
        calls.append("gemini")
        return BatchGenerationOutput(questions=[question])

    monkeypatch.setattr(generator, "_call_gemini_api_with_retry", gemini)

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            calls.append("ninerouter")
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    result = await generator.generate_questions([slot], [chunk])
    assert len(result.questions) == 1
    assert calls == ["ninerouter", "gemini"]
    assert generator.last_question_provenance[0]["provider"] == "gemini"
    assert generator.last_fallback_reason == "PROVIDER_UNAVAILABLE"


@pytest.mark.asyncio
async def test_gemini_primary_quota_still_falls_back_to_groq(monkeypatch):
    slot, chunk = sample()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-groq-key")
    monkeypatch.setattr(settings, "GROQ_GENERATION_MODEL", "unit-groq")
    monkeypatch.setattr(settings, "GROQ_GENERATION_TPM_BUDGET", 30000)
    generator = LLMGenerator(api_key="unit-gemini-key")
    question = generator._generate_mock_questions([slot], [chunk]).model_dump(mode="json")["questions"][0]
    question["slot_index"] = 1
    calls = []

    async def gemini(*_):
        calls.append("gemini")
        raise QuotaExhaustedError()

    monkeypatch.setattr(generator, "_call_gemini_api_with_retry", gemini)

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            calls.append("groq")
            assert url == fallback.GROQ_URL

            class Response:
                status_code = 200
                headers = {}

                def json(self):
                    return {"choices": [{"finish_reason": "stop", "message": {
                        "content": __import__("json").dumps({"questions": [question]})}}]}

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    result = await generator.generate_questions([slot], [chunk])
    assert len(result.questions) == 1
    assert calls == ["gemini", "groq"]
    assert generator.last_question_provenance[0]["provider"] == "groq"


@pytest.mark.asyncio
async def test_kiro_429_does_not_wait_for_long_retry_after(monkeypatch):
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unit")
    calls = []
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(fallback.asyncio, "sleep", fake_sleep)

    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, *, json, headers):
            calls.append(url)

            class Response:
                status_code = 429
                headers = {"retry-after": "3600"}

                def json(self):
                    return {"error": {"message": "SERVICE_REQUEST_RATE_EXCEEDED"}}

            return Response()

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    with pytest.raises(GenerationError) as error:
        await fallback.groq_generate(generator, [slot], [chunk], "vi", [], "ninerouter")
    assert error.value.code == "RATE_LIMIT"
    assert calls == [fallback.NINEROUTER_URL]
    assert waits == []


@pytest.mark.asyncio
async def test_kiro_request_has_total_wall_timeout(monkeypatch):
    slot, chunk = sample()
    generator = LLMGenerator(api_key="unit")
    monkeypatch.setattr(settings, "NINEROUTER_WALL_TIMEOUT_SECONDS", .01)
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
            await asyncio.sleep(.1)

    monkeypatch.setattr(fallback.httpx, "AsyncClient", Client)
    with pytest.raises(GenerationError) as error:
        await fallback.groq_generate(generator, [slot], [chunk], "vi", [], "ninerouter")
    assert error.value.code == "NETWORK_ERROR"
    assert calls == [fallback.NINEROUTER_URL]
