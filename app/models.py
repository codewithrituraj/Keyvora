"""SQLAlchemy ORM models and Pydantic request/response schemas."""

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.config import ALLOWED_DURATIONS, MAX_DURATION_SECONDS
from app.database import Base


class TestResult(Base):
    """Persisted typing test result (optional, anonymous)."""

    __tablename__ = "test_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    level: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    duration: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    wpm: Mapped[float] = mapped_column(Float, nullable=False)
    raw_wpm: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    consistency: Mapped[float] = mapped_column(Float, nullable=False)
    correct_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    incorrect_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    extra_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    missed_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ResultCreate(BaseModel):
    """Validated payload for submitting a completed typing test."""

    level: Literal["beginner", "learner", "master", "custom"]
    duration: int = Field(..., ge=1, le=MAX_DURATION_SECONDS)
    wpm: float = Field(..., ge=0, le=500)
    raw_wpm: float = Field(..., ge=0, le=600)
    accuracy: float = Field(..., ge=0, le=100)
    consistency: float = Field(..., ge=0, le=100)
    correct_chars: int = Field(..., ge=0, le=100000)
    incorrect_chars: int = Field(..., ge=0, le=100000)
    extra_chars: int = Field(..., ge=0, le=100000)
    missed_chars: int = Field(..., ge=0, le=100000)

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, value: int) -> int:
        """Ensure duration does not exceed 300s and matches allowed presets (or <=300 for custom)."""
        if value > MAX_DURATION_SECONDS:
            raise ValueError(f"Duration cannot exceed {MAX_DURATION_SECONDS} seconds.")
        if value not in ALLOWED_DURATIONS:
            raise ValueError(
                f"Duration must be one of {list(ALLOWED_DURATIONS)} seconds."
            )
        return value


class ResultResponse(BaseModel):
    """API response after saving a typing test result."""

    id: int | None
    saved: bool
    level: str
    duration: int
    wpm: float
    raw_wpm: float
    accuracy: float
    consistency: float


class WordsResponse(BaseModel):
    """API response for shuffled word lists."""

    level: str
    count: int
    words: list[str]


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    database_enabled: bool
