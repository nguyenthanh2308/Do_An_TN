from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from typing import Optional
import os


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Environment
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "Hệ thống sinh đề thi tự động RAG & LLMs"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"

    # Database URLs
    DATABASE_URL: str = Field(
        repr=False
    )
    TEST_DATABASE_URL: str = Field(
        repr=False
    )

    # Gemini Developer API (Free Tier)
    GEMINI_API_KEY: str = Field(default="")
    GROQ_API_KEY: str = Field(default="", repr=False)
    NINEROUTER_API_KEY: str = Field(default="", repr=False)
    NINEROUTER_GENERATION_MODEL: str = Field(default="kr/claude-sonnet-4.5")
    NINEROUTER_FALLBACK_ENABLED: bool = Field(default=False)
    GENERATION_PRIMARY_PROVIDER: str = Field(default="gemini", pattern="^(gemini|ninerouter|apivn)$")
    APIVN_API_KEY: str = Field(default="", repr=False)
    APIVN_GENERATION_MODEL: str = Field(default="deepseek-v4.1-flash")
    APIVN_GENERATION_RPM_BUDGET: int = Field(default=4, ge=1)
    APIVN_GENERATION_TPM_BUDGET: int = Field(default=30000, ge=1)
    APIVN_GENERATION_CONCURRENCY: int = Field(default=2, ge=1, le=3)
    APIVN_WALL_TIMEOUT_SECONDS: float = Field(default=100, ge=10, le=180)
    APIVN_REQUEST_ATTEMPTS: int = Field(default=2, ge=1, le=4)
    APIVN_BATCH_SIZE: int = Field(default=4, ge=1, le=5)
    APIVN_CONTEXT_NEIGHBORS: int = Field(default=3, ge=0, le=6)
    APIVN_RETRIEVAL_CANDIDATE_K: int = Field(default=40, ge=1, le=100)
    APIVN_MAX_COMPLETION_TOKENS: int = Field(default=8192, ge=256, le=16384)
    GROQ_GENERATION_MODEL: str = Field(default="openai/gpt-oss-120b")
    GENERATION_FALLBACK_ENABLED: bool = Field(default=True)
    GENERATION_QUOTA_PACING_ENABLED: bool = Field(default=True)
    GENERATION_SEMANTIC_REVIEW_ENABLED: bool = Field(default=True)
    GENERATION_CLAIM_REVIEW_ENABLED: bool = Field(default=False)
    GENERATION_REVIEW_PROVIDER: str = Field(default="same", pattern="^(same|ninerouter)$")
    GEMINI_GENERATION_RPM_BUDGET: int = Field(default=12, ge=1)
    GEMINI_CONTEXT_NEIGHBORS: int = Field(default=0, ge=0, le=2)
    GEMINI_GENERATION_TPM_BUDGET: int = Field(default=180000, ge=1)
    GROQ_GENERATION_RPM_BUDGET: int = Field(default=20, ge=1)
    GROQ_GENERATION_TPM_BUDGET: int = Field(default=7000, ge=1)
    NINEROUTER_GENERATION_RPM_BUDGET: int = Field(default=4, ge=1)
    NINEROUTER_GENERATION_TPM_BUDGET: int = Field(default=30000, ge=1)
    NINEROUTER_BATCH_SIZE: int = Field(default=5, ge=1, le=5)
    NINEROUTER_WALL_TIMEOUT_SECONDS: float = Field(default=90, ge=10, le=600)
    NINEROUTER_MAX_COMPLETION_TOKENS: int = Field(default=4096, ge=256, le=4096)
    GROQ_MAX_COMPLETION_TOKENS: int = Field(default=1536, ge=256, le=4096)
    GEMINI_GENERATION_MODEL: str = Field(default="gemini-3.5-flash-lite")
    GEMINI_EMBEDDING_MODEL: str = Field(default="gemini-embedding-001")
    EMBEDDING_DIMENSION: int = Field(default=768)
    EMBEDDING_BATCH_SIZE: int = Field(default=8, ge=1, le=100)
    EMBEDDING_REQUESTS_PER_MINUTE: int = Field(default=80, ge=1)
    EMBEDDING_TOKENS_PER_MINUTE: int = Field(default=24000, ge=1)
    EMBEDDING_CACHE_DIRECTORY: str = Field(default="data/embedding_cache")

    # JWT Authentication
    JWT_SECRET: str = Field(
        min_length=32, repr=False
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Storage & RAG Settings
    CHROMA_PERSIST_DIRECTORY: str = Field(default="data/chroma")
    CHROMA_INDEX_VERSION: str = Field(default="v1")
    UPLOAD_DIR: str = Field(default="uploads")
    RETRIEVAL_CANDIDATE_K: int = Field(default=20)
    CHUNK_TARGET_TOKENS: int = Field(default=800)
    CHUNK_OVERLAP_TOKENS: int = Field(default=150)
    MAX_DOCUMENT_SIZE_BYTES: int = 20 * 1024 * 1024  # 20 MiB
    MIN_VALID_EXTRACTED_CHARS: int = 100

    # Rate Limiting
    RATE_LIMIT_AUTH: str = "10/minute"
    RATE_LIMIT_UPLOAD: str = "10/minute"
    RATE_LIMIT_GENERATION: str = "5/minute"
    RATE_LIMIT_READ: str = "100/minute"

    def get_safe_db_url(self) -> str:
        """Returns database URL with password masked."""
        try:
            from sqlalchemy.engine import make_url
            url = make_url(self.DATABASE_URL)
            return str(url._replace(password="***"))
        except Exception:
            return "postgresql+asyncpg://***"


settings = Settings()
