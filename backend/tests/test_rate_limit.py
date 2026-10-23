import pytest
import httpx
from app.core.config import settings
from app.core.rate_limiter import limiter


@pytest.mark.asyncio
async def test_auth_rate_limit_exceeded(client: httpx.AsyncClient):
    """Test vượt ngưỡng auth rate limit (10/phút) trả 429 và header Retry-After."""
    limiter.reset()

    # Send 10 requests (all should proceed, either 401 or 422, but not 429)
    for i in range(10):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": f"ratelimit_{i}@example.com", "password": "WrongPassword123"},
        )
        assert resp.status_code in [401, 422], f"Request {i+1} got unexpected status: {resp.status_code}"

    # 11th request must trigger rate limit 429
    rate_limited_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit_11@example.com", "password": "WrongPassword123"},
    )
    assert rate_limited_resp.status_code == 429

    # Check Retry-After header
    assert "Retry-After" in rate_limited_resp.headers
    retry_after = rate_limited_resp.headers["Retry-After"]
    assert int(retry_after) > 0

    # Check standard error envelope
    body = rate_limited_resp.json()
    assert body["code"] == "RATE_LIMIT_EXCEEDED"
    assert "details" in body
    assert "retry_after" in body["details"]
    assert "request_id" in body

    # Check that secrets or stack traces are not leaked
    body_str = str(body)
    assert "secret" not in body_str.lower()
    assert "traceback" not in body_str.lower()
