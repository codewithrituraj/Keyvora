"""SQLAlchemy ORM models and Pydantic request/response schemas."""

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.config import (
    ALLOWED_DEV_LANGUAGES,
    ALLOWED_DURATIONS,
    MAX_DURATION_SECONDS,
)
from app.database import Base


class User(Base):
    """Registered user account (Google OAuth or username + password)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str | None] = mapped_column(
        String(40), unique=True, nullable=True, index=True
    )
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_sub: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True, index=True
    )
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Result(Base):
    """Completed typing test result (anonymous or linked to a user)."""

    __tablename__ = "results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="standard", index=True
    )
    language: Mapped[str | None] = mapped_column(String(24), nullable=True)
    duration: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    wpm: Mapped[float] = mapped_column(Float, nullable=False)
    raw_wpm: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    consistency: Mapped[float] = mapped_column(Float, nullable=False)
    symbol_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    correct_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incorrect_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extra_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missed_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    client_test_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class KeyStat(Base):
    """Cumulative per-key typing performance for a user's keyboard heatmap."""

    __tablename__ = "key_stats"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_user_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mistakes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class XPProfile(Base):
    """User's RPG progression: XP, player level, and daily streak."""

    __tablename__ = "xp_profile"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_active_date: Mapped[str | None] = mapped_column(String(10), nullable=True)


class UserBadge(Base):
    """Unlocked achievement badge for a user."""

    __tablename__ = "badges"
    __table_args__ = (UniqueConstraint("user_id", "badge_id", name="uq_user_badge"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    badge_id: Mapped[str] = mapped_column(String(40), nullable=False)
    unlocked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class KeyStatInput(BaseModel):
    """Per-key stats captured during a test."""

    key: str = Field(..., min_length=1, max_length=16)
    attempts: int = Field(..., ge=1, le=50000)
    mistakes: int = Field(..., ge=0, le=50000)
    avg_ms: float = Field(..., ge=0, le=10000)


class ResultCreate(BaseModel):
    """Validated payload for submitting a completed typing test."""

    level: Literal["beginner", "learner", "master", "custom", "developer"]
    mode: Literal["standard", "custom", "developer"] = "standard"
    language: str | None = Field(default=None, max_length=24)
    duration: int = Field(..., ge=1, le=MAX_DURATION_SECONDS)
    wpm: float = Field(..., ge=0, le=500)
    raw_wpm: float = Field(..., ge=0, le=600)
    accuracy: float = Field(..., ge=0, le=100)
    consistency: float = Field(..., ge=0, le=100)
    symbol_accuracy: float | None = Field(default=None, ge=0, le=100)
    correct_chars: int = Field(..., ge=0, le=100000)
    incorrect_chars: int = Field(..., ge=0, le=100000)
    extra_chars: int = Field(..., ge=0, le=100000)
    missed_chars: int = Field(..., ge=0, le=100000)
    key_stats: list[KeyStatInput] = Field(default_factory=list, max_length=128)
    client_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    client_test_id: str | None = Field(default=None, max_length=64)
    created_at: str | None = Field(default=None, max_length=40)

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, value: int) -> int:
        """Ensure duration does not exceed 300s and matches allowed presets."""
        if value > MAX_DURATION_SECONDS:
            raise ValueError(f"Duration cannot exceed {MAX_DURATION_SECONDS} seconds.")
        if value not in ALLOWED_DURATIONS:
            raise ValueError(
                f"Duration must be one of {list(ALLOWED_DURATIONS)} seconds."
            )
        return value

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in ALLOWED_DEV_LANGUAGES:
            raise ValueError(f"Unsupported developer language: {value}")
        return value


class ResultResponse(BaseModel):
    """API response after saving a typing test result."""

    id: int | None
    saved: bool
    level: str
    mode: str
    language: str | None = None
    duration: int
    wpm: float
    raw_wpm: float
    accuracy: float
    consistency: float
    symbol_accuracy: float | None = None
    xp_gained: int = 0
    xp_total: int = 0
    player_level: int = 1
    streak: int = 0
    new_badges: list[str] = Field(default_factory=list)


class SurvivalScoreCreate(BaseModel):
    """Validated payload for submitting a Survival Mode game score."""

    level: Literal["beginner", "learner", "master"]
    score: int = Field(..., ge=0, le=2000000)
    wave: int = Field(..., ge=1, le=200)
    wpm: float = Field(..., ge=0, le=350)
    accuracy: float = Field(..., ge=0, le=100)
    words_destroyed: int = Field(..., ge=0, le=20000)
    longest_combo: int = Field(..., ge=0, le=20000)
    duration_seconds: int = Field(..., ge=1, le=7200)
    client_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    client_score_id: str | None = Field(default=None, max_length=64)
    created_at: str | None = Field(default=None, max_length=40)


class GuestMergePayload(BaseModel):
    """Payload sent from client localStorage when a guest signs in or signs up."""

    results: list[ResultCreate] = Field(default_factory=list, max_length=500)
    key_stats: list[KeyStatInput] = Field(default_factory=list, max_length=128)
    survival_scores: list[SurvivalScoreCreate] = Field(default_factory=list, max_length=200)
    client_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class SignupPayload(BaseModel):
    """Two-field sign-up request (username + password) + CSRF token."""

    username: str = Field(..., min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=6, max_length=128)
    csrf_token: str = Field(..., min_length=8)


class LoginPayload(BaseModel):
    """Username + password login request + CSRF token."""

    username: str = Field(..., min_length=1, max_length=30)
    password: str = Field(..., min_length=1, max_length=128)
    csrf_token: str = Field(..., min_length=8)


class EmailUpdatePayload(BaseModel):
    """Optional recovery email update in profile settings."""

    email: str = Field(..., min_length=3, max_length=255)
    csrf_token: str = Field(..., min_length=8)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        clean = value.strip().lower()
        if "@" not in clean or "." not in clean.split("@")[-1]:
            raise ValueError("Please enter a valid email address.")
        return clean


class WordsResponse(BaseModel):
    """API response for shuffled word lists."""

    level: str
    count: int
    words: list[str]


class DevSnippetsResponse(BaseModel):
    """API response for shuffled developer code snippets."""

    language: str
    count: int
    snippets: list[str]


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    database_enabled: bool
    google_oauth_enabled: bool = False


class RateLimitBucket(Base):
    """Serverless-safe per-IP rate limit bucket stored in the database."""

    __tablename__ = "rate_limits"

    bucket_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    window_start: Mapped[float] = mapped_column(Float, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class PasswordResetToken(Base):
    """Hashed single-use password reset token."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ForgotPasswordPayload(BaseModel):
    """Request a password reset email for an account with a recovery email."""

    identifier: str = Field(..., min_length=3, max_length=255)
    csrf_token: str = Field(..., min_length=8)


class ResetPasswordPayload(BaseModel):
    """Complete a password reset using a valid reset token."""

    token: str = Field(..., min_length=16, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)
    csrf_token: str = Field(..., min_length=8)


class Certificate(Base):
    """Tamper-proof verified typing certificate linked to a stored result."""

    __tablename__ = "certificates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    verification_id: Mapped[str] = mapped_column(
        String(48), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    result_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("results.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SurvivalScore(Base):
    """Completed Survival Mode game score."""

    __tablename__ = "survival_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    wave: Mapped[int] = mapped_column(Integer, nullable=False)
    wpm: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    words_destroyed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    longest_combo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    client_score_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class CertificateCreate(BaseModel):
    """Request to issue a verified certificate for an owned >=60s result."""

    result_id: int = Field(..., ge=1)


class Battle(Base):
    """Finished 1v1 typing battle record."""

    __tablename__ = "battles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    room_code: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    language: Mapped[str | None] = mapped_column(String(24), nullable=True)
    duration_or_null: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    winner_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)


class BattlePlayer(Base):
    """Participant outcome in a finished 1v1 typing battle."""

    __tablename__ = "battle_players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    battle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("battles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    wpm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    finished: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    xp_gained: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
