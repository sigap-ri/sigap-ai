"""Konfigurasi dari environment variable (dan file .env saat development)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    embed_model: str = "intfloat/multilingual-e5-small"
    embed_device: str = "cpu"
    embed_batch_size: int = Field(default=32, ge=1)
    embed_max_chars: int = Field(default=1000, ge=50)

    ai_merge_threshold: float = Field(default=0.90, gt=0, le=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
