from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Read from environment variables first, then the .env file in the repo root."""

    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = "sqlite:///./syncdesk.db"
    # SecretStr prints as ********, so the value cannot slip into a log by accident.
    github_webhook_secret: SecretStr = SecretStr("")


@lru_cache
def get_settings() -> Settings:
    """FastAPI dependency: read once per process, and replaceable in tests."""
    return Settings()
