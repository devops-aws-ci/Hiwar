"""Application settings loaded from environment / .env file.

All paths are resolved relative to the backend directory so the app
behaves the same regardless of the current working directory.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ directory (parent of app/)
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration, overridable via backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Database ---
    database_url: str = "sqlite:///./hiwar.db"

    # --- Auth / JWT ---
    secret_key: str = "insecure-dev-key-change-me"
    access_token_expire_minutes: int = 10080  # 7 days: chat sessions are long-lived
    jwt_algorithm: str = "HS256"
    # Open self-registration (POST /api/auth/register). Disable in prod to
    # restrict account creation to invitations / admin seeding.
    allow_registration: bool = True

    # --- Uploads (message attachments) ---
    upload_dir: str = "./uploads"
    max_upload_size_mb: int = 10

    # --- History import ---
    # Hard cap on the size of an uploaded import file (JSON / CSV / Slack zip).
    max_import_size_mb: int = 200
    # Domain used to build placeholder emails for imported authors that have
    # no email in the source (e.g. Slack bots, deleted users).
    imported_user_email_domain: str = "import.hiwar.local"

    # --- CORS ---
    cors_origins: str = "http://localhost:8080"

    # --- Test mode (set by tests/conftest.py) ---
    testing: bool = False

    @field_validator("database_url")
    @classmethod
    def _anchor_sqlite_path(cls, v: str) -> str:
        """Make relative SQLite paths absolute (anchored to backend/)."""
        prefix = "sqlite:///"
        if v.startswith(prefix):
            raw = v[len(prefix):]
            p = Path(raw)
            if raw and not p.is_absolute():
                return prefix + str((BACKEND_DIR / raw).resolve())
        return v

    @property
    def upload_path(self) -> Path:
        """Absolute path of the uploads directory (created on demand)."""
        p = Path(self.upload_dir)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        return p.resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_import_size_bytes(self) -> int:
        return self.max_import_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor (import-safe, test-overridable)."""
    return Settings()
