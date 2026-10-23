import uuid
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.core.rate_limiter import limiter, custom_rate_limit_exceeded_handler
from app.core.errors import (
    AppException,
    app_exception_handler,
    validation_exception_handler,
    unhandled_exception_handler,
)
from app.api.v1.api import api_router
from app.api.v1.endpoints.health import health_check

logger = logging.getLogger("do_an_tn")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: check database connection
    logger.info("Khởi động Backend API...")
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info(f"Kết nối cơ sở dữ liệu thành công: {settings.get_safe_db_url()}")
        # Reconcile interrupted jobs from previous restart
        from app.services.job_runner import reconcile_interrupted_jobs_on_startup
        await reconcile_interrupted_jobs_on_startup()
    except Exception as e:
        logger.error(f"Lỗi kết nối cơ sở dữ liệu khi khởi động: {e}")

    yield

    # Shutdown
    logger.info("Đang tắt Backend API và giải phóng kết nối database...")
    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    lifespan=lifespan,
)

# Slowapi Rate Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, custom_rate_limit_exceeded_handler)

# Custom Error Handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# CORS Middleware for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_and_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Root health endpoint for AC: GET /health
app.add_api_route("/health", health_check, methods=["GET"], tags=["health"])

# Include v1 API router
app.include_router(api_router, prefix=settings.API_V1_STR)
