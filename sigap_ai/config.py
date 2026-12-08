"""Konfigurasi dari environment variable (dan file .env saat development)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    embed_model: str = "intfloat/multilingual-e5-small"
    embed_device: str = "cpu"
    embed_batch_size: int = Field(default=32, ge=1)
    embed_max_chars: int = Field(default=1000, ge=50)

    ai_merge_threshold: float = Field(default=0.90, gt=0, le=1)
    ai_merge_radius_m: float = Field(default=500, gt=0)

    # Bearer token wajib dari backend. Kosong = tidak dicek (hanya Space privat/lokal).
    ai_service_token: SecretStr | None = None

    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_reasoning_effort: Literal["low", "medium", "high"] = "low"
    llm_timeout_s: float = Field(default=30, gt=0)
    llm_max_completion_tokens: int = Field(default=4096, ge=256)
    llm_max_laporan: int = Field(default=25, ge=1)
    llm_deskripsi_max_chars: int = Field(default=500, ge=50)


@lru_cache
def get_settings() -> Settings:
    return Settings()
