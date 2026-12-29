"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings backed by .env."""

    APP_NAME: str = "Pisuke AI Browser Agent"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "dev-secret-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DATABASE_URL: str = ""

    # Groq powers both the LangGraph LLM planner and free Whisper STT fallback
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    GROQ_WHISPER_MODEL: str = "whisper-large-v3-turbo"

    # Safety limits for agent execution
    MAX_AGENT_STEPS: int = 12
    MAX_STEP_RETRIES: int = 2
    ACTION_TIMEOUT_SECONDS: int = 20
    REQUIRE_APPROVAL_FOR_SENSITIVE: bool = True
    EXPECTED_EXTENSION_VERSION: str = "1.3.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        """Split comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is parsed once."""
    return Settings()
