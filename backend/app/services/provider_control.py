import asyncio

from app.core.config import settings

PROVIDER_SEMAPHORE = asyncio.Semaphore(1)
APIVN_PROVIDER_SEMAPHORE = asyncio.Semaphore(settings.APIVN_GENERATION_CONCURRENCY)
