"""Application configuration and constants for Keyvora."""

import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DEV_DATA_DIR = DATA_DIR / "dev"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

ALLOWED_DURATIONS: tuple[int, ...] = (
    15,
    30,
    45,
    60,
    90,
    120,
    150,
    180,
    210,
    240,
    270,
    300,
)
MAX_DURATION_SECONDS: int = 300
ALLOWED_LEVELS: tuple[str, ...] = ("beginner", "learner", "master")
ALLOWED_RESULT_LEVELS: tuple[str, ...] = (
    "beginner",
    "learner",
    "master",
    "custom",
    "developer",
)
ALLOWED_DEV_LANGUAGES: tuple[str, ...] = (
    "python",
    "javascript",
    "java",
    "cpp",
    "sql",
    "html_css",
    "terminal",
)
DEV_LANGUAGE_LABELS: dict[str, str] = {
    "python": "Python",
    "javascript": "JavaScript",
    "java": "Java",
    "cpp": "C++",
    "sql": "SQL",
    "html_css": "HTML / CSS",
    "terminal": "Terminal & Git",
}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    keyvora_env: str = "development"
    keyvora_host: str = "127.0.0.1"
    keyvora_port: int = 8000
    base_url: str = os.getenv(
        "BASE_URL", os.getenv("KEYVORA_BASE_URL", "http://localhost:8000")
    )
    keyvora_database_url: str = os.getenv(
        "KEYVORA_DATABASE_URL",
        "sqlite:////tmp/keyvora.db"
        if os.getenv("VERCEL")
        else f"sqlite:///{BASE_DIR / 'keyvora.db'}",
    )
    keyvora_enable_db: bool = True

    secret_key: str = os.getenv(
        "SECRET_KEY", "dev-only-insecure-keyvora-secret-change-in-production"
    )
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")

    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def google_oauth_enabled(self) -> bool:
        """Return True when both Google OAuth credentials are configured."""
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def is_https(self) -> bool:
        """Return True when BASE_URL uses HTTPS."""
        return self.base_url.strip().lower().startswith("https://")


settings = Settings()
