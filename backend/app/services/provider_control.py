import asyncio

# One provider request at a time in the supported single-process deployment.
PROVIDER_SEMAPHORE = asyncio.Semaphore(1)
