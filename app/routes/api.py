"""JSON API endpoints for Keyvora."""

from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    HealthResponse,
    ResultCreate,
    ResultResponse,
    TestResult,
    WordsResponse,
)
from app.word_service import get_shuffled_words

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return service health and database status."""
    return HealthResponse(
        status="ok",
        version="1.0.0",
        database_enabled=settings.keyvora_enable_db,
    )


@router.get("/words", response_model=WordsResponse)
def get_words(
    level: Literal["beginner", "learner", "master"] = Query(
        default="beginner",
        description="Difficulty level for word list.",
    ),
    count: int = Query(
        default=120,
        ge=1,
        le=1000,
        description="Number of shuffled words to return.",
    ),
) -> WordsResponse:
    """Return a shuffled list of words for the requested level without consecutive repeats."""
    words = get_shuffled_words(level=level, count=count)
    return WordsResponse(level=level, count=len(words), words=words)


@router.post("/results", response_model=ResultResponse, status_code=201)
def create_result(
    payload: ResultCreate,
    db: Session | None = Depends(get_db),
) -> ResultResponse:
    """Optionally persist an anonymous completed typing test result."""
    if db is None:
        return ResultResponse(
            id=None,
            saved=False,
            level=payload.level,
            duration=payload.duration,
            wpm=payload.wpm,
            raw_wpm=payload.raw_wpm,
            accuracy=payload.accuracy,
            consistency=payload.consistency,
        )

    record = TestResult(
        level=payload.level,
        duration=payload.duration,
        wpm=payload.wpm,
        raw_wpm=payload.raw_wpm,
        accuracy=payload.accuracy,
        consistency=payload.consistency,
        correct_chars=payload.correct_chars,
        incorrect_chars=payload.incorrect_chars,
        extra_chars=payload.extra_chars,
        missed_chars=payload.missed_chars,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return ResultResponse(
        id=record.id,
        saved=True,
        level=record.level,
        duration=record.duration,
        wpm=record.wpm,
        raw_wpm=record.raw_wpm,
        accuracy=record.accuracy,
        consistency=record.consistency,
    )
