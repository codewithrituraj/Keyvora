"""JSON API endpoints for Keyvora."""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dev_service import get_shuffled_snippets
from app.models import (
    Certificate,
    DevSnippetsResponse,
    HealthResponse,
    KeyStat,
    Result,
    ResultCreate,
    ResultResponse,
    User,
    UserBadge,
    WordsResponse,
    XPProfile,
)
from app.rpg import (
    BADGE_CATALOG,
    calculate_xp_award,
    level_from_xp,
    record_user_result,
)
from app.security import get_current_user
from app.word_service import get_shuffled_words

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return service health, database status, and Google OAuth configuration."""
    return HealthResponse(
        status="ok",
        version="2.0.0",
        database_enabled=settings.keyvora_enable_db,
        google_oauth_enabled=settings.google_oauth_enabled,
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


@router.get("/dev-snippets", response_model=DevSnippetsResponse)
def get_dev_snippets(
    language: Literal[
        "python", "javascript", "java", "cpp", "sql", "html_css", "terminal"
    ] = Query(default="python", description="Programming language or command set."),
    count: int = Query(default=15, ge=1, le=100, description="Number of snippets."),
) -> DevSnippetsResponse:
    """Return shuffled developer code snippets without consecutive repeats."""
    snippets = get_shuffled_snippets(language=language, count=count)
    return DevSnippetsResponse(language=language, count=len(snippets), snippets=snippets)


@router.post("/results", response_model=ResultResponse, status_code=201)
def create_result(
    payload: ResultCreate,
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> ResultResponse:
    """Persist a completed typing test result and update XP, streak, badges, and key stats."""
    if db is None:
        xp_gained = calculate_xp_award(
            payload.wpm,
            payload.accuracy,
            payload.level,
            payload.duration,
            payload.correct_chars,
        )
        return ResultResponse(
            id=None,
            saved=False,
            level=payload.level,
            mode=payload.mode,
            language=payload.language,
            duration=payload.duration,
            wpm=payload.wpm,
            raw_wpm=payload.raw_wpm,
            accuracy=payload.accuracy,
            consistency=payload.consistency,
            symbol_accuracy=payload.symbol_accuracy,
            xp_gained=xp_gained,
            xp_total=xp_gained,
            player_level=1,
            streak=1,
            new_badges=[],
        )

    record, xp_gained, xp_total, player_level, streak, new_badges = record_user_result(
        db=db,
        user_id=user.id if user else None,
        payload=payload,
    )

    return ResultResponse(
        id=record.id,
        saved=True,
        level=record.level,
        mode=record.mode,
        language=record.language,
        duration=record.duration,
        wpm=record.wpm,
        raw_wpm=record.raw_wpm,
        accuracy=record.accuracy,
        consistency=record.consistency,
        symbol_accuracy=record.symbol_accuracy,
        xp_gained=xp_gained,
        xp_total=xp_total,
        player_level=player_level,
        streak=streak,
        new_badges=new_badges,
    )


def _bucket_key(dt: datetime, granularity: str) -> str:
    if granularity == "monthly":
        return dt.strftime("%Y-%m")
    if granularity == "weekly":
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return dt.strftime("%Y-%m-%d")


@router.get("/progress")
def get_progress(
    granularity: Literal["daily", "weekly", "monthly"] = Query(default="daily"),
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Return timeline charts, personal bests, calendar activity, and recent tests for the logged-in user."""
    if user is None or db is None:
        return {
            "authenticated": False,
            "total_tests": 0,
            "total_seconds": 0,
            "bests": {},
            "timeline": [],
            "calendar": {},
            "recent": [],
        }

    rows = (
        db.query(Result)
        .filter(Result.user_id == user.id)
        .order_by(Result.created_at.asc())
        .all()
    )

    bests: dict[str, dict] = {}
    calendar: dict[str, int] = defaultdict(int)
    buckets: dict[str, list[Result]] = defaultdict(list)
    total_seconds = 0

    for r in rows:
        total_seconds += r.duration
        dt = r.created_at
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        calendar[dt.strftime("%Y-%m-%d")] += 1
        buckets[_bucket_key(dt, granularity)].append(r)

        pb_key = f"{r.level}_{r.duration}"
        if pb_key not in bests or r.wpm > bests[pb_key]["wpm"]:
            bests[pb_key] = {
                "level": r.level,
                "duration": r.duration,
                "wpm": round(r.wpm, 1),
                "accuracy": round(r.accuracy, 1),
            }

    timeline = []
    for label in sorted(buckets.keys()):
        grp = buckets[label]
        n = len(grp)
        timeline.append(
            {
                "label": label,
                "wpm": round(sum(x.wpm for x in grp) / n, 1),
                "accuracy": round(sum(x.accuracy for x in grp) / n, 1),
                "consistency": round(sum(x.consistency for x in grp) / n, 1),
                "count": n,
            }
        )

    recent_rows = list(reversed(rows[-25:]))
    recent_ids = [r.id for r in recent_rows]
    cert_map: dict[int, str] = {}
    if recent_ids:
        certs = (
            db.query(Certificate)
            .filter(
                Certificate.result_id.in_(recent_ids),
                Certificate.revoked == False,  # noqa: E712
            )
            .all()
        )
        cert_map = {c.result_id: c.verification_id for c in certs}

    recent = [
        {
            "id": r.id,
            "level": r.level,
            "mode": r.mode,
            "language": r.language,
            "duration": r.duration,
            "wpm": round(r.wpm, 1),
            "raw_wpm": round(r.raw_wpm, 1),
            "accuracy": round(r.accuracy, 1),
            "consistency": round(r.consistency, 1),
            "symbol_accuracy": round(r.symbol_accuracy, 1)
            if r.symbol_accuracy is not None
            else None,
            "certificate_id": cert_map.get(r.id),
            "created_at": r.created_at.isoformat(),
        }
        for r in recent_rows
    ]

    return {
        "authenticated": True,
        "total_tests": len(rows),
        "total_seconds": total_seconds,
        "bests": bests,
        "timeline": timeline,
        "calendar": dict(calendar),
        "recent": recent,
        "certificates": [
            {
                "verification_id": c.verification_id,
                "result_id": c.result_id,
                "wpm": round(r.wpm),
                "accuracy": round(r.accuracy, 1),
                "level": f"{r.level} ({r.language})" if r.language else r.level,
                "duration": r.duration,
                "date": r.created_at.strftime("%Y-%m-%d"),
            }
            for r in recent_rows
            for c in (
                db.query(Certificate)
                .filter(
                    Certificate.user_id == user.id,
                    Certificate.revoked == False,  # noqa: E712
                )
                .all()
            )
            if c.result_id == r.id
        ],
    }


@router.get("/heatmap")
def get_heatmap(
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Return cumulative per-key heatmap statistics for the logged-in user."""
    if user is None or db is None:
        return {"authenticated": False, "keys": []}
    stats = db.query(KeyStat).filter(KeyStat.user_id == user.id).all()
    return {
        "authenticated": True,
        "keys": [
            {
                "key": s.key,
                "attempts": s.attempts,
                "mistakes": s.mistakes,
                "avg_ms": round(s.avg_ms, 1),
            }
            for s in stats
        ],
    }


@router.get("/profile")
def get_profile(
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Return XP, player level progress, daily streak, and badge unlock status."""
    if user is None or db is None:
        return {
            "authenticated": False,
            "xp": 0,
            "level": 1,
            "xp_floor": 0,
            "xp_next": 100,
            "streak": 0,
            "last_active_date": None,
            "badges": [
                {**b, "unlocked": False, "unlocked_at": None} for b in BADGE_CATALOG
            ],
        }

    prof = db.query(XPProfile).filter(XPProfile.user_id == user.id).first()
    xp = prof.xp if prof else 0
    lvl, floor_xp, next_xp = level_from_xp(xp)
    unlocked_map = {
        b.badge_id: b.unlocked_at.isoformat()
        for b in db.query(UserBadge).filter(UserBadge.user_id == user.id).all()
    }
    badges = [
        {
            **b,
            "unlocked": b["id"] in unlocked_map,
            "unlocked_at": unlocked_map.get(b["id"]),
        }
        for b in BADGE_CATALOG
    ]

    return {
        "authenticated": True,
        "xp": xp,
        "level": lvl,
        "xp_floor": floor_xp,
        "xp_next": next_xp,
        "streak": prof.streak if prof else 0,
        "last_active_date": prof.last_active_date if prof else None,
        "badges": badges,
    }
