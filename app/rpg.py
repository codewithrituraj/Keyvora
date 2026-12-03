"""XP, player level, daily streak, badge evaluation, and key-stat merging logic."""

from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models import KeyStat, Result, ResultCreate, UserBadge, XPProfile

LEVEL_XP_MULTIPLIERS: dict[str, float] = {
    "beginner": 1.0,
    "learner": 1.25,
    "master": 1.6,
    "developer": 1.75,
    "custom": 0.9,
}

MIN_CHARS_FOR_XP = 20
MAX_EFFECTIVE_WPM = 220.0
MAX_XP_PER_TEST = 600
SHORT_TEST_DAILY_XP_CAP = 150
BATTLE_DAILY_XP_CAP = 300

BADGE_CATALOG: tuple[dict[str, str], ...] = (
    {"id": "first_test", "name": "First Test", "desc": "Complete your first typing test"},
    {"id": "ten_tests", "name": "10 Tests", "desc": "Complete 10 typing tests"},
    {"id": "streak_7", "name": "7-Day Streak", "desc": "Practice 7 days in a row"},
    {"id": "streak_30", "name": "30-Day Streak", "desc": "Practice 30 days in a row"},
    {"id": "acc_95", "name": "95% Accuracy", "desc": "Finish a test with 95%+ accuracy"},
    {"id": "wpm_40", "name": "40 WPM", "desc": "Reach 40+ WPM in a test"},
    {"id": "wpm_60", "name": "60 WPM", "desc": "Reach 60+ WPM in a test"},
    {"id": "wpm_80", "name": "80 WPM", "desc": "Reach 80+ WPM in a test"},
    {"id": "wpm_100", "name": "100 WPM", "desc": "Reach 100+ WPM in a test"},
    {"id": "master_cleared", "name": "Master Level Cleared", "desc": "Complete a Master level test"},
    {"id": "marathon_300", "name": "Marathon", "desc": "Complete a 300-second (5-minute) test"},
    {"id": "dev_debut", "name": "Developer Mode Debut", "desc": "Complete a Developer Mode test"},
    {"id": "cert_master", "name": "Certificate Master", "desc": "Earn your first verified typing certificate"},
    {"id": "survivor", "name": "Survivor", "desc": "Reach Wave 10 in Survival Mode"},
    {"id": "first_blood", "name": "First Blood", "desc": "Win your first 1v1 typing battle"},
    {"id": "battle_ready", "name": "Battle Ready", "desc": "Play 10 typing battles"},
    {"id": "undefeated", "name": "Undefeated", "desc": "Win 5 typing battles in a row"},
)


def calculate_xp_award(
    wpm: float,
    accuracy: float,
    level: str,
    duration: int,
    correct_chars: int,
) -> int:
    """
    Calculate XP earned for a completed test.
    Anti-farming: requires at least MIN_CHARS_FOR_XP correct characters and caps
    effective WPM and per-test XP.
    """
    if correct_chars < MIN_CHARS_FOR_XP or wpm <= 0 or duration <= 0:
        return 0
    effective_wpm = min(float(wpm), MAX_EFFECTIVE_WPM)
    acc_factor = max(0.2, min(1.0, float(accuracy) / 100.0))
    dur_factor = max(0.25, float(duration) / 60.0)
    mult = LEVEL_XP_MULTIPLIERS.get(level, 1.0)
    xp = round(effective_wpm * acc_factor * dur_factor * 1.2 * mult)
    return max(5, min(MAX_XP_PER_TEST, xp))


def xp_threshold_for_level(player_level: int) -> int:
    """Cumulative XP required to reach `player_level` (Level 1 = 0 XP)."""
    if player_level <= 1:
        return 0
    return 100 * (player_level - 1) * player_level // 2


def level_from_xp(xp: int) -> tuple[int, int, int]:
    """Return (player_level, current_level_floor_xp, next_level_xp)."""
    lvl = 1
    while xp >= xp_threshold_for_level(lvl + 1):
        lvl += 1
    return lvl, xp_threshold_for_level(lvl), xp_threshold_for_level(lvl + 1)


def update_streak(
    current_streak: int,
    last_active_date: str | None,
    today_str: str,
) -> tuple[int, str]:
    """Compute updated daily streak given YYYY-MM-DD strings in user's local timezone."""
    try:
        today = date.fromisoformat(today_str)
    except ValueError:
        today = datetime.now(timezone.utc).date()
        today_str = today.isoformat()

    if not last_active_date:
        return 1, today_str

    try:
        prev = date.fromisoformat(last_active_date)
    except ValueError:
        return 1, today_str

    if prev == today:
        return max(1, current_streak), today_str
    if prev == today - timedelta(days=1):
        return max(1, current_streak) + 1, today_str
    if prev > today:
        # Clock skew guard: keep existing streak if recorded date is ahead
        return max(1, current_streak), last_active_date
    return 1, today_str


def evaluate_badges(
    total_tests: int,
    streak: int,
    wpm: float,
    accuracy: float,
    level: str,
    mode: str,
    duration: int,
    correct_chars: int,
) -> list[str]:
    """Return all badge IDs earned based on this test and cumulative stats."""
    earned: list[str] = []
    if total_tests >= 1:
        earned.append("first_test")
    if total_tests >= 10:
        earned.append("ten_tests")
    if streak >= 7:
        earned.append("streak_7")
    if streak >= 30:
        earned.append("streak_30")

    if correct_chars >= MIN_CHARS_FOR_XP:
        if accuracy >= 95.0:
            earned.append("acc_95")
        if wpm >= 40.0:
            earned.append("wpm_40")
        if wpm >= 60.0:
            earned.append("wpm_60")
        if wpm >= 80.0:
            earned.append("wpm_80")
        if wpm >= 100.0:
            earned.append("wpm_100")

    if level == "master" and correct_chars >= MIN_CHARS_FOR_XP:
        earned.append("master_cleared")
    if duration >= 300 and correct_chars >= MIN_CHARS_FOR_XP:
        earned.append("marathon_300")
    if mode == "developer" and correct_chars >= MIN_CHARS_FOR_XP:
        earned.append("dev_debut")
    return earned


def merge_key_stats_for_user(db: Session, user_id: int, items: list) -> None:
    """Merge per-key attempts, mistakes, and weighted avg_ms into `key_stats`."""
    for item in items:
        key = item.key
        existing = (
            db.query(KeyStat)
            .filter(KeyStat.user_id == user_id, KeyStat.key == key)
            .first()
        )
        if existing is None:
            db.add(
                KeyStat(
                    user_id=user_id,
                    key=key,
                    attempts=item.attempts,
                    mistakes=item.mistakes,
                    avg_ms=round(item.avg_ms, 2),
                )
            )
        else:
            total_attempts = existing.attempts + item.attempts
            if total_attempts > 0:
                weighted_ms = (
                    (existing.avg_ms * existing.attempts)
                    + (item.avg_ms * item.attempts)
                ) / total_attempts
            else:
                weighted_ms = existing.avg_ms
            existing.attempts = total_attempts
            existing.mistakes += item.mistakes
            existing.avg_ms = round(weighted_ms, 2)


def record_user_result(
    db: Session,
    user_id: int | None,
    payload: ResultCreate,
) -> tuple[Result, int, int, int, int, list[str]]:
    """
    Persist a typing result, and if `user_id` is set, update XP, streak,
    cumulative key stats, and unlocked badges.
    Returns (Result, xp_gained, xp_total, player_level, streak, new_badges).
    """
    if user_id is not None and payload.client_test_id:
        dup = (
            db.query(Result)
            .filter(
                Result.user_id == user_id,
                Result.client_test_id == payload.client_test_id,
            )
            .first()
        )
        if dup is not None:
            prof = db.query(XPProfile).filter(XPProfile.user_id == user_id).first()
            return (
                dup,
                0,
                prof.xp if prof else 0,
                prof.level if prof else 1,
                prof.streak if prof else 0,
                [],
            )

    created_dt = datetime.now(timezone.utc)
    if payload.created_at:
        try:
            created_dt = datetime.fromisoformat(payload.created_at.replace("Z", "+00:00"))
        except ValueError:
            pass

    record = Result(
        user_id=user_id,
        level=payload.level,
        mode=payload.mode,
        language=payload.language,
        duration=payload.duration,
        wpm=payload.wpm,
        raw_wpm=payload.raw_wpm,
        accuracy=payload.accuracy,
        consistency=payload.consistency,
        symbol_accuracy=payload.symbol_accuracy,
        correct_chars=payload.correct_chars,
        incorrect_chars=payload.incorrect_chars,
        extra_chars=payload.extra_chars,
        missed_chars=payload.missed_chars,
        client_test_id=payload.client_test_id,
        created_at=created_dt,
    )
    db.add(record)
    db.flush()

    if user_id is None:
        xp_gained = calculate_xp_award(
            payload.wpm, payload.accuracy, payload.level, payload.duration, payload.correct_chars
        )
        db.commit()
        db.refresh(record)
        return record, xp_gained, xp_gained, 1, 1, []

    # Merge key stats
    if payload.key_stats:
        merge_key_stats_for_user(db, user_id, payload.key_stats)

    # Update XP & streak
    profile = db.query(XPProfile).filter(XPProfile.user_id == user_id).first()
    if profile is None:
        profile = XPProfile(user_id=user_id, xp=0, level=1, streak=0, last_active_date=None)
        db.add(profile)
        db.flush()

    xp_gained = calculate_xp_award(
        payload.wpm, payload.accuracy, payload.level, payload.duration, payload.correct_chars
    )
    today_str = payload.client_date or created_dt.date().isoformat()
    if payload.duration < 60 and xp_gained > 0:
        window_start = created_dt - timedelta(hours=24)
        prior_short = (
            db.query(Result)
            .filter(
                Result.user_id == user_id,
                Result.id != record.id,
                Result.duration < 60,
                Result.created_at >= window_start,
            )
            .all()
        )
        short_xp_today = sum(
            calculate_xp_award(r.wpm, r.accuracy, r.level, r.duration, r.correct_chars)
            for r in prior_short
        )
        xp_gained = min(xp_gained, max(0, SHORT_TEST_DAILY_XP_CAP - short_xp_today))

    profile.xp += xp_gained
    new_lvl, _, _ = level_from_xp(profile.xp)
    profile.level = new_lvl

    new_streak, active_date = update_streak(profile.streak, profile.last_active_date, today_str)
    profile.streak = new_streak
    profile.last_active_date = active_date

    # Evaluate badges
    total_tests = db.query(Result).filter(Result.user_id == user_id).count()
    candidate_badges = evaluate_badges(
        total_tests=total_tests,
        streak=profile.streak,
        wpm=payload.wpm,
        accuracy=payload.accuracy,
        level=payload.level,
        mode=payload.mode,
        duration=payload.duration,
        correct_chars=payload.correct_chars,
    )
    existing_badges = {
        b.badge_id
        for b in db.query(UserBadge).filter(UserBadge.user_id == user_id).all()
    }
    new_badges: list[str] = []
    for bid in candidate_badges:
        if bid not in existing_badges:
            db.add(UserBadge(user_id=user_id, badge_id=bid))
            existing_badges.add(bid)
            new_badges.append(bid)

    db.commit()
    db.refresh(record)
    return record, xp_gained, profile.xp, profile.level, profile.streak, new_badges


def validate_survival_payload(payload) -> str | None:
    """Return an error message if a Survival score payload has impossible values, else None."""
    max_words = max(5, payload.duration_seconds * 4)
    if payload.words_destroyed > max_words:
        return "Submitted words_destroyed exceeds humanly possible rate for duration."
    max_wave = 1 + (payload.words_destroyed // 3) + (payload.duration_seconds // 5)
    if payload.wave > max_wave:
        return "Submitted wave is unreachable for the duration and words destroyed."
    if payload.longest_combo > payload.words_destroyed:
        return "Longest combo cannot exceed words destroyed."
    max_score = payload.words_destroyed * 250 + 500
    if payload.score > max_score:
        return "Submitted score exceeds maximum possible score for words destroyed."
    return None


def calculate_survival_xp(score: int, accuracy: float, words_destroyed: int, duration_seconds: int) -> int:
    """Compute XP for Survival Mode with anti-farming guard for very short games."""
    if words_destroyed < 5 or duration_seconds < 10 or score <= 0:
        return 0
    acc_factor = max(0.25, min(1.0, accuracy / 100.0))
    return max(10, min(500, round((score / 25.0) * acc_factor)))


def record_survival_score(
    db: Session,
    user_id: int | None,
    payload,
) -> tuple:
    """Persist a SurvivalScore and update XP, streak, and Survivor badge."""
    from app.models import SurvivalScore

    if user_id is not None and payload.client_score_id:
        dup = (
            db.query(SurvivalScore)
            .filter(
                SurvivalScore.user_id == user_id,
                SurvivalScore.client_score_id == payload.client_score_id,
            )
            .first()
        )
        if dup is not None:
            prof = db.query(XPProfile).filter(XPProfile.user_id == user_id).first()
            return (
                dup,
                0,
                prof.xp if prof else 0,
                prof.level if prof else 1,
                prof.streak if prof else 0,
                [],
            )

    created_dt = datetime.now(timezone.utc)
    if payload.created_at:
        try:
            created_dt = datetime.fromisoformat(payload.created_at.replace("Z", "+00:00"))
        except ValueError:
            pass

    record = SurvivalScore(
        user_id=user_id,
        level=payload.level,
        score=payload.score,
        wave=payload.wave,
        wpm=payload.wpm,
        accuracy=payload.accuracy,
        words_destroyed=payload.words_destroyed,
        longest_combo=payload.longest_combo,
        duration_seconds=payload.duration_seconds,
        client_score_id=payload.client_score_id,
        created_at=created_dt,
    )
    db.add(record)
    db.flush()

    xp_gained = calculate_survival_xp(
        payload.score, payload.accuracy, payload.words_destroyed, payload.duration_seconds
    )

    if user_id is None:
        db.commit()
        db.refresh(record)
        return record, xp_gained, xp_gained, 1, 1, []

    profile = db.query(XPProfile).filter(XPProfile.user_id == user_id).first()
    if profile is None:
        profile = XPProfile(user_id=user_id, xp=0, level=1, streak=0, last_active_date=None)
        db.add(profile)
        db.flush()

    profile.xp += xp_gained
    new_lvl, _, _ = level_from_xp(profile.xp)
    profile.level = new_lvl

    today_str = payload.client_date or created_dt.date().isoformat()
    new_streak, active_date = update_streak(profile.streak, profile.last_active_date, today_str)
    profile.streak = new_streak
    profile.last_active_date = active_date

    existing_badges = {
        b.badge_id
        for b in db.query(UserBadge).filter(UserBadge.user_id == user_id).all()
    }
    new_badges: list[str] = []
    if (
        payload.wave >= 10
        and payload.duration_seconds >= 10
        and payload.words_destroyed >= 5
        and "survivor" not in existing_badges
    ):
        db.add(UserBadge(user_id=user_id, badge_id="survivor"))
        new_badges.append("survivor")

    db.commit()
    db.refresh(record)
    return record, xp_gained, profile.xp, profile.level, profile.streak, new_badges


def calculate_battle_xp(
    result: str,
    wpm: float,
    accuracy: float,
    elapsed_seconds: float,
    disqualified: bool = False,
) -> int:
    """
    Compute XP for a finished 1v1 typing battle.
    Anti-farming: 0 XP for battles <10s, forfeits, or disqualified players.
    """
    if disqualified or result == "forfeit" or elapsed_seconds < 10.0 or wpm <= 0:
        return 0
    effective_wpm = min(float(wpm), MAX_EFFECTIVE_WPM)
    acc_factor = max(0.3, min(1.0, float(accuracy) / 100.0))
    base = effective_wpm * acc_factor * 0.65
    if result == "win":
        xp = round(base * 1.45) + 25
    elif result == "draw":
        xp = round(base * 1.15) + 12
    else:
        xp = round(base * 0.85) + 5
    return max(10, min(180, xp))


def record_finished_battle(
    db: Session,
    room_code: str,
    mode: str,
    level: str,
    language: str | None,
    duration_or_null: int | None,
    created_at: datetime,
    finished_at: datetime,
    winner_user_id: int | None,
    status: str,
    elapsed_seconds: float,
    players_data: list[dict],
) -> dict[int, dict]:
    """
    Persist a finished Battle + BattlePlayers, and award XP, streaks, and
    battle badges to logged-in participants. Returns per-user_id reward info.
    """
    from app.models import Battle, BattlePlayer

    battle = Battle(
        room_code=room_code,
        mode=mode,
        level=level,
        language=language,
        duration_or_null=duration_or_null,
        created_at=created_at,
        finished_at=finished_at,
        winner_user_id=winner_user_id,
        status=status,
    )
    db.add(battle)
    db.flush()

    today_start = datetime(
        finished_at.year, finished_at.month, finished_at.day, tzinfo=timezone.utc
    )
    rewards_by_user: dict[int, dict] = {}

    for pdata in players_data:
        uid = pdata.get("user_id")
        res_str = pdata["result"]
        disq = bool(pdata.get("disqualified", False))
        raw_xp = calculate_battle_xp(
            result=res_str,
            wpm=float(pdata["wpm"]),
            accuracy=float(pdata["accuracy"]),
            elapsed_seconds=elapsed_seconds,
            disqualified=disq,
        )

        xp_gained = 0
        if uid is not None and raw_xp > 0:
            earned_today = (
                db.query(BattlePlayer)
                .join(Battle, BattlePlayer.battle_id == Battle.id)
                .filter(
                    BattlePlayer.user_id == uid,
                    Battle.finished_at >= today_start,
                )
                .with_entities(BattlePlayer.xp_gained)
                .all()
            )
            used_today = sum(int(row[0] or 0) for row in earned_today)
            remaining_cap = max(0, BATTLE_DAILY_XP_CAP - used_today)
            xp_gained = min(raw_xp, remaining_cap)

        bp = BattlePlayer(
            battle_id=battle.id,
            user_id=uid,
            display_name=pdata["display_name"][:80],
            wpm=round(float(pdata["wpm"]), 2),
            accuracy=round(float(pdata["accuracy"]), 2),
            progress=round(float(pdata["progress"]), 2),
            finished=bool(pdata.get("finished", False)),
            result=res_str,
            xp_gained=xp_gained,
        )
        db.add(bp)
        db.flush()

        if uid is not None:
            profile = db.query(XPProfile).filter(XPProfile.user_id == uid).first()
            if profile is None:
                profile = XPProfile(
                    user_id=uid, xp=0, level=1, streak=0, last_active_date=None
                )
                db.add(profile)
                db.flush()

            profile.xp += xp_gained
            new_lvl, _, _ = level_from_xp(profile.xp)
            profile.level = new_lvl

            today_str = finished_at.date().isoformat()
            new_streak, active_date = update_streak(
                profile.streak, profile.last_active_date, today_str
            )
            profile.streak = new_streak
            profile.last_active_date = active_date

            existing_badges = {
                b.badge_id
                for b in db.query(UserBadge).filter(UserBadge.user_id == uid).all()
            }
            history_rows = (
                db.query(BattlePlayer.result)
                .join(Battle, BattlePlayer.battle_id == Battle.id)
                .filter(BattlePlayer.user_id == uid)
                .order_by(Battle.finished_at.desc(), Battle.id.desc())
                .all()
            )
            total_battles = len(history_rows)
            has_win = any(r[0] == "win" for r in history_rows)
            win_streak_5 = len(history_rows) >= 5 and all(
                r[0] == "win" for r in history_rows[:5]
            )

            new_badges: list[str] = []
            if has_win and "first_blood" not in existing_badges:
                db.add(UserBadge(user_id=uid, badge_id="first_blood"))
                new_badges.append("first_blood")
            if total_battles >= 10 and "battle_ready" not in existing_badges:
                db.add(UserBadge(user_id=uid, badge_id="battle_ready"))
                new_badges.append("battle_ready")
            if win_streak_5 and "undefeated" not in existing_badges:
                db.add(UserBadge(user_id=uid, badge_id="undefeated"))
                new_badges.append("undefeated")

            rewards_by_user[uid] = {
                "xp_gained": xp_gained,
                "xp_total": profile.xp,
                "player_level": profile.level,
                "streak": profile.streak,
                "new_badges": new_badges,
            }

    db.commit()
    return rewards_by_user
