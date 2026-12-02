"""Survival Mode API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SurvivalScore, SurvivalScoreCreate, User
from app.rpg import (
    calculate_survival_xp,
    record_survival_score,
    validate_survival_payload,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/survival", tags=["survival"])


@router.post("/scores", status_code=201)
def submit_survival_score(
    payload: SurvivalScoreCreate,
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Validate and record a Survival Mode game score."""
    err = validate_survival_payload(payload)
    if err is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=err,
        )

    if db is None:
        xp_gained = calculate_survival_xp(
            payload.score, payload.accuracy, payload.words_destroyed, payload.duration_seconds
        )
        return {
            "id": None,
            "saved": False,
            "xp_gained": xp_gained,
            "xp_total": xp_gained,
            "player_level": 1,
            "streak": 1,
            "new_badges": [],
        }

    record, xp_gained, xp_total, player_level, streak, new_badges = record_survival_score(
        db=db,
        user_id=user.id if user else None,
        payload=payload,
    )
    return {
        "id": record.id,
        "saved": True,
        "xp_gained": xp_gained,
        "xp_total": xp_total,
        "player_level": player_level,
        "streak": streak,
        "new_badges": new_badges,
    }


@router.get("/best")
def get_survival_best(
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Return personal Survival high scores per level for the logged-in user."""
    if user is None or db is None:
        return {"authenticated": False, "bests": {}}

    rows = (
        db.query(SurvivalScore)
        .filter(SurvivalScore.user_id == user.id)
        .order_by(SurvivalScore.score.desc())
        .all()
    )
    bests: dict[str, dict] = {}
    for r in rows:
        if r.level not in bests:
            bests[r.level] = {
                "level": r.level,
                "score": r.score,
                "wave": r.wave,
                "wpm": round(r.wpm, 1),
                "accuracy": round(r.accuracy, 1),
                "words_destroyed": r.words_destroyed,
                "longest_combo": r.longest_combo,
            }
    return {"authenticated": True, "bests": bests}
