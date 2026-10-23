from slowapi import Limiter
from slowapi.util import get_remote_address
from fastapi import Request, Response
from fastapi.responses import JSONResponse
import math
import uuid


def get_rate_limit_key(request: Request) -> str:
    """Rate limit by user id if authenticated, else IP address."""
    user = getattr(request.state, "user", None)
    if user and hasattr(user, "id"):
        return f"user:{user.id}"
    return get_remote_address(request)


limiter = Limiter(
    key_func=get_rate_limit_key,
    default_limits=["100/minute"],
    storage_uri="memory://",
)


def custom_rate_limit_exceeded_handler(request: Request, exc: Exception) -> Response:
    """Returns HTTP 429 with Retry-After header and standard error envelope."""
    # exc has .detail or .retry_after
    retry_after = getattr(exc, "retry_after", 60)
    if retry_after is None:
        retry_after = 60
    else:
        try:
            retry_after = int(math.ceil(float(retry_after)))
        except (ValueError, TypeError):
            retry_after = 60

    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(retry_after)},
        content={
            "code": "RATE_LIMIT_EXCEEDED",
            "message": "Quá tần suất yêu cầu cho phép. Vui lòng thử lại sau.",
            "request_id": request_id,
            "details": {
                "retry_after": retry_after,
            },
        },
    )
