"""Application configuration with file-based secret loading."""
import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32


def _read_secret_file(path: str, field_name: str) -> str:
    file_path = Path(path)
    if not file_path.is_file():
        raise ValueError(f"{field_name} file is missing or unreadable: {path}")
    try:
        value = file_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValueError(f"{field_name} file is unreadable: {path}") from exc
    if not value:
        raise ValueError(f"{field_name} file is empty: {path}")
    return value


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    APP_NAME: str = "AntLeads"
    APP_ENV: str = "development"
    DEBUG: bool = False
    PUBLIC_BASE_URL: str = ""

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173", "*"]

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./antleads.db"

    # AI Scoring
    AI_SCORING_ENABLED: bool = True
    AI_MODEL_NAME: str = "gpt-4"
    OPENAI_API_KEY: str = ""

    # Task automation
    AUTO_TASK_ENABLED: bool = True
    DEFAULT_FOLLOW_UP_DAYS: int = 3

    # Authentication
    AUTH_ENABLED: bool = True
    SESSION_SECRET_KEY: str = "dev-only-insecure-session-secret-change-me"
    SESSION_SECRET_KEY_FILE: str = ""
    SESSION_SECRET_KEY_PREVIOUS: str = ""
    SESSION_SECRET_KEY_PREVIOUS_FILE: str = ""
    SESSION_SECRET_KEY_PREVIOUS_EXPIRES_AT: str = ""
    SESSION_COOKIE_NAME: str = "antleads_session"
    SESSION_COOKIE_SECURE: bool = True
    SESSION_MAX_AGE: int = 60 * 60 * 24 * 7  # 7 days

    # MCP/API key authentication for non-admin API access
    MCP_API_KEY: str = ""
    MCP_API_KEY_FILE: str = ""

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() in {"production", "prod"}

    def _resolve_secret(
        self,
        name: str,
        file_path: str,
        value: str,
        required_in_prod: bool = True,
    ) -> str:
        production = self.is_production
        if production and os.environ.get(name):
            raise ValueError(
                f"{name} must be provided through {name}_FILE in production; direct environment values are not accepted"
            )
        if file_path:
            resolved = _read_secret_file(file_path, name)
        else:
            resolved = value.strip()
        if production and required_in_prod:
            if not resolved:
                raise ValueError(f"{name} is required in production via {name}_FILE")
            if len(resolved) < MIN_SECRET_LENGTH:
                raise ValueError(f"{name} must be at least {MIN_SECRET_LENGTH} characters")
        return resolved

    @model_validator(mode="after")
    def load_file_secrets(self):
        self.SESSION_SECRET_KEY = self._resolve_secret(
            "SESSION_SECRET_KEY",
            self.SESSION_SECRET_KEY_FILE or os.environ.get("SESSION_SECRET_KEY_FILE", ""),
            self.SESSION_SECRET_KEY,
        )
        previous_file = self.SESSION_SECRET_KEY_PREVIOUS_FILE or os.environ.get(
            "SESSION_SECRET_KEY_PREVIOUS_FILE", ""
        )
        if previous_file:
            self.SESSION_SECRET_KEY_PREVIOUS = self._resolve_secret(
                "SESSION_SECRET_KEY_PREVIOUS",
                previous_file,
                self.SESSION_SECRET_KEY_PREVIOUS,
                required_in_prod=False,
            )
        self.MCP_API_KEY = self._resolve_secret(
            "MCP_API_KEY",
            self.MCP_API_KEY_FILE or os.environ.get("MCP_API_KEY_FILE", ""),
            self.MCP_API_KEY,
        )
        return self


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
