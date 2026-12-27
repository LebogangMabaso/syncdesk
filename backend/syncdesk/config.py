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

    # Made by `python -m syncdesk.set_password`. The password itself is never stored.
    dashboard_password_hash: SecretStr = SecretStr("")
    # A public demo: made-up events, a pretend Trello and no password.
    demo_mode: bool = False

    trello_api_key: SecretStr = SecretStr("")
    trello_token: SecretStr = SecretStr("")
    trello_board_id: str = ""
    trello_todo_list_id: str = ""
    trello_done_list_id: str = ""
    trello_base_url: str = "https://api.trello.com/1"

    @property
    def trello_is_configured(self) -> bool:
        return all(
            (
                self.trello_api_key.get_secret_value(),
                self.trello_token.get_secret_value(),
                self.trello_board_id,
                self.trello_todo_list_id,
                self.trello_done_list_id,
            )
        )


@lru_cache
def get_settings() -> Settings:
    """FastAPI dependency: read once per process, and replaceable in tests."""
    return Settings()
