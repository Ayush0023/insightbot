"""App settings, read from environment variables or a .env file.

Nothing secret is written in code. Copy .env.example to .env and fill in your own key.
"""
import os
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "InsightBot"
    data_dir: str = "./data"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # LLM provider: auto | gemini | groq | pollinations | ollama | offline (rule-based, no AI) | fake (tests)
    # auto (default) tries, per request: Groq (if GROQ_API_KEY is set) -> Gemini (if GEMINI_API_KEY is set)
    # -> Pollinations (free, no key) -> offline rules. Any failure (bad key, quota, timeout, outage,
    # unreadable answer) moves on to the next, so the app never stops working.
    llm_provider: Literal["auto", "gemini", "groq", "pollinations", "ollama", "offline", "fake"] = "auto"
    llm_model: str = ""  # empty = provider default (Gemini: auto-pick newest flash model)
    llm_timeout_seconds: float = 15.0
    # After an AI failure, skip that provider for this many seconds.
    llm_cooldown_seconds: float = 60.0
    llm_temperature: float = 0.1

    gemini_api_key: str = ""
    groq_api_key: str = ""
    pollinations_enabled: bool = True  # used by auto; set false to skip it
    pollinations_api_key: str = ""  # optional; without it the free public endpoint is used
    pollinations_timeout_seconds: float = 15.0
    ollama_base_url: str = "http://localhost:11434"

    # Agent
    max_fix_attempts: int = 2          # how many times the agent may repair a failing SQL query
    max_result_rows: int = 500         # rows returned to the browser (a LIMIT is added if missing)
    query_timeout_seconds: float = 10.0

    # Uploads
    max_upload_mb: int = 20
    max_rows_per_table: int = 500_000

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()  # set by Render automatically
        if render_host and f"https://{render_host}" not in origins:
            origins.append(f"https://{render_host}")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
