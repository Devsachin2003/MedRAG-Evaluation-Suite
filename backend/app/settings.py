"""Validated configuration; importing the API never opens a database or downloads models."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

BACKEND_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_ROOT / ".env")


class Settings(BaseModel):
    environment: str = "development"
    api_token: str = ""
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    judge_model: str = "llama-3.1-8b-instant"
    data_dir: Path = BACKEND_ROOT / "data"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    max_text_chars: int = Field(default=2_000_000, ge=1000, le=5_000_000)
    max_pdf_pages: int = Field(default=200, ge=1, le=1000)
    pdf_timeout_seconds: int = Field(default=15, ge=1, le=60)
    pdf_memory_mb: int = Field(default=512, ge=128, le=2048)
    max_collection_chunks: int = Field(default=20_000, ge=1, le=100_000)
    request_timeout: float = Field(default=60, gt=0, le=300)
    requests_per_minute: int = Field(default=60, ge=1, le=10000)
    benchmark_path: Path | None = None
    warmup: bool = True

    @model_validator(mode="after")
    def validate_production(self):
        if self.environment not in {"development", "production"}:
            raise ValueError("MEDRAG_ENV must be development or production")
        if "*" in self.cors_origins:
            raise ValueError("Configure explicit CORS origins; wildcards are not supported")
        if self.environment == "production" and len(self.api_token) < 32:
            raise ValueError("Production requires MEDRAG_API_TOKEN of at least 32 characters")
        for field in ("data_dir", "benchmark_path"):
            path = getattr(self, field)
            if path is not None and not path.is_absolute():
                setattr(self, field, (BACKEND_ROOT / path).resolve())
        return self


@lru_cache
def get_settings() -> Settings:
    values = {}
    mapping = {
        "MEDRAG_ENV": "environment",
        "MEDRAG_API_TOKEN": "api_token",
        "GROQ_API_KEY": "groq_api_key",
        "GROQ_MODEL": "groq_model",
        "GROQ_JUDGE_MODEL": "judge_model",
        "MEDRAG_DATA_DIR": "data_dir",
        "MAX_UPLOAD_BYTES": "max_upload_bytes",
        "MAX_TEXT_CHARS": "max_text_chars",
        "MAX_PDF_PAGES": "max_pdf_pages",
        "PDF_TIMEOUT_SECONDS": "pdf_timeout_seconds",
        "PDF_MEMORY_MB": "pdf_memory_mb",
        "MAX_COLLECTION_CHUNKS": "max_collection_chunks",
        "PROVIDER_TIMEOUT_SECONDS": "request_timeout",
        "REQUESTS_PER_MINUTE": "requests_per_minute",
        "MEDRAG_BENCHMARK_PATH": "benchmark_path",
        "EMBEDDING_WARMUP": "warmup",
    }
    for env, field in mapping.items():
        if os.getenv(env):
            values[field] = os.environ[env]
    if "CORS_ORIGINS" in os.environ:
        values["cors_origins"] = [v.strip() for v in os.environ["CORS_ORIGINS"].split(",") if v.strip()]
    return Settings(**values)
