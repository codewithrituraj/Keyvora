"""Application configuration and constants for Keyvora."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

ALLOWED_DURATIONS: tuple[int, ...] = (60, 90, 120, 150, 180, 210, 240, 270, 300)
MAX_DURATION_SECONDS: int = 300
ALLOWED_LEVELS: tuple[str, ...] = ("beginner", "learner", "master")
ALLOWED_RESULT_LEVELS: tuple[str, ...] = ("beginner", "learner", "master", "custom")


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    keyvora_env: str = "development"
    keyvora_host: str = "127.0.0.1"
    keyvora_port: int = 8000
    keyvora_base_url: str = "http://127.0.0.1:8000"
    keyvora_database_url: str = f"sqlite:///{BASE_DIR / 'keyvora.db'}"
    keyvora_enable_db: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
