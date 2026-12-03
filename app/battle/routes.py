"""FastAPI HTTP and WebSocket routes for 1v1 Typing Battle."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
import time
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.battle.connection_manager import ConnectionManager, is_valid_ws_origin
from app.battle.room_manager import RoomManager
from app.battle.schemas import (
    CreateRoomRequest,
    WSLeaveMessage,
    WSPingMessage,
    WSPongMessage,
    WSProgressMessage,
    WSReadyMessage,
    WSRematchMessage,
    is_valid_room_code_format,
    normalize_room_code,
    parse_ws_message,
)
from app.config import ALLOWED_DEV_LANGUAGES, DEV_LANGUAGE_LABELS, settings
from app.database import SessionLocal, get_db
from app.models import Battle, BattlePlayer, User
from app.routes.pages import render_page, templates
from app.security import SlidingWindowRateLimiter, get_current_user
from app.seo import INTERNAL_LINKS, PAGES, PageSEO, build_json_ld

router = APIRouter(tags=["battle"])

conn_manager = ConnectionManager()
room_manager = RoomManager(conn_manager)

battle_create_limiter = SlidingWindowRateLimiter(max_requests=12, window_seconds=60)
battle_join_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60)
_wrong_code_hits: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def _record_wrong_room_guess(ip: str) -> None:
    """Slow down and eventually block repeated wrong room-code guesses per IP."""
    now = time.monotonic()
    q = _wrong_code_hits[ip]
    while q and now - q[0] > 60.0:
        q.popleft()
    q.append(now)
    if len(q) >= 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid room code attempts. Please wait a minute.",
        )
    if len(q) >= 4:
        await asyncio.sleep(0.5)


def _battle_page_context(request: Request, initial_room_code: str | None = None) -> dict:
    base_url = (
        settings.base_url.rstrip("/")
        if settings.keyvora_env == "production" and settings.base_url
        else str(request.base_url).rstrip("/")
    )
    page = PageSEO(
        path=request.url.path,
        title="1v1 Typing Battle | Keyvora",
        description="Challenge a friend to a real-time 1v1 typing battle in a private room on Keyvora.",
        h1="1v1 Typing Battle",
        subtitle="Create a private room, share the code, and race head-to-head in real time.",
        is_test_page=False,
    )
    dev_langs = [
        {"id": lang, "label": DEV_LANGUAGE_LABELS[lang]}
        for lang in ALLOWED_DEV_LANGUAGES
    ]
    return {
        "page": page,
        "canonical_url": f"{base_url}{page.path}",
        "base_url": base_url,
        "json_ld": build_json_ld(page, base_url),
        "internal_links": INTERNAL_LINKS,
        "google_oauth_enabled": settings.google_oauth_enabled,
        "dev_languages": dev_langs,
        "initial_room_code": initial_room_code,
        "noindex": True,
    }


@router.get("/battle", response_class=HTMLResponse)
def battle_landing_page(request: Request) -> HTMLResponse:
    """Render the 1v1 Typing Battle create/join & room interface."""
    return templates.TemplateResponse(
        request=request,
        name="battle.html",
        context=_battle_page_context(request, initial_room_code=None),
    )


@router.get("/battle/join/{code}", response_class=HTMLResponse)
def battle_join_page(request: Request, code: str) -> HTMLResponse:
    """Render the battle page pre-filled with an invite room code (noindex)."""
    normalized = normalize_room_code(code)
    return templates.TemplateResponse(
        request=request,
        name="battle.html",
        context=_battle_page_context(request, initial_room_code=normalized),
    )


@router.get("/typing-battle", response_class=HTMLResponse)
def typing_battle_seo_page(request: Request) -> HTMLResponse:
    """Render the public SEO landing page for 1v1 Typing Battle."""
    return render_page(request, PAGES["/typing-battle"], "typing_battle.html")


@router.post("/api/battle/rooms", status_code=201)
def create_battle_room(
    payload: CreateRoomRequest,
    request: Request,
    db: Session | None = Depends(get_db),
) -> dict:
    """Create a new private 1v1 battle room and return its code & invite link."""
    battle_create_limiter.check(request, "battle_create", db=db)
    room = room_manager.create_room(
        mode=payload.mode,
        level=payload.level,
        language=payload.language,
        duration=payload.duration,
    )
    base_url = str(request.base_url).rstrip("/")
    return {
        "room_code": room.room_code,
        "join_url": f"{base_url}/battle/join/{room.room_code}",
        "mode": room.mode,
        "level": room.level,
        "language": room.language,
        "duration": room.duration,
    }


@router.get("/api/battle/rooms/{code}")
async def check_battle_room(
    code: str,
    request: Request,
    reconnect_token: str | None = Query(default=None, max_length=64),
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Check whether a battle room code exists and can be joined."""
    battle_join_limiter.check(request, "battle_join", db=db)
    normalized = normalize_room_code(code)
    ip = _client_ip(request)

    if not is_valid_room_code_format(normalized):
        await _record_wrong_room_guess(ip)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid room code. Codes are 6 characters (letters and digits).",
        )

    room, err_code, err_msg = room_manager.check_joinable(
        normalized,
        reconnect_token=reconnect_token,
        user_id=user.id if user else None,
    )
    if room is None:
        if err_code == "room_not_found":
            await _record_wrong_room_guess(ip)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err_msg)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=err_msg)

    return {
        "room_code": room.room_code,
        "mode": room.mode,
        "level": room.level,
        "language": room.language,
        "duration": room.duration,
        "state": room.state,
        "player_count": len(room.players),
        "joinable": True,
    }


@router.get("/api/battle/stats")
def get_battle_stats(
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Return battle statistics and last 10 battles for the logged-in user."""
    if user is None or db is None:
        return {"authenticated": False}

    rows = (
        db.query(BattlePlayer, Battle)
        .join(Battle, BattlePlayer.battle_id == Battle.id)
        .filter(BattlePlayer.user_id == user.id)
        .order_by(Battle.finished_at.desc(), Battle.id.desc())
        .all()
    )

    battles_played = len(rows)
    wins = sum(1 for bp, _ in rows if bp.result == "win")
    losses = sum(1 for bp, _ in rows if bp.result in ("loss", "forfeit"))
    draws = sum(1 for bp, _ in rows if bp.result == "draw")
    win_rate = round((wins / battles_played) * 100.0, 1) if battles_played else 0.0
    best_wpm = round(max((bp.wpm for bp, _ in rows), default=0.0), 1)

    recent_battles = []
    for bp, b in rows[:10]:
        opp = (
            db.query(BattlePlayer)
            .filter(BattlePlayer.battle_id == b.id, BattlePlayer.id != bp.id)
            .first()
        )
        recent_battles.append(
            {
                "battle_id": b.id,
                "room_code": b.room_code,
                "mode": b.mode,
                "level": b.level,
                "language": b.language,
                "duration": b.duration_or_null,
                "result": bp.result,
                "wpm": round(bp.wpm, 1),
                "accuracy": round(bp.accuracy, 1),
                "progress": round(bp.progress, 1),
                "xp_gained": bp.xp_gained,
                "opponent_name": opp.display_name if opp else "Opponent",
                "opponent_wpm": round(opp.wpm, 1) if opp else 0.0,
                "finished_at": b.finished_at.isoformat(),
            }
        )

    return {
        "authenticated": True,
        "battles_played": battles_played,
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "win_rate": win_rate,
        "best_wpm": best_wpm,
        "recent_battles": recent_battles,
    }


def _resolve_ws_user(websocket: WebSocket) -> tuple[int | None, str | None]:
    """Read authenticated user from Starlette session cookie on WebSocket handshake."""
    session_data = getattr(websocket, "session", None)
    if not session_data:
        return None, None
    user_id = session_data.get("user_id")
    if not user_id or not settings.keyvora_enable_db:
        return None, None
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user:
            return user.id, user.display_name or user.username
        return None, None
    finally:
        db.close()


@router.websocket("/ws/battle/{room_code}")
async def battle_websocket(
    websocket: WebSocket,
    room_code: str,
    name: str | None = Query(default=None, max_length=32),
    reconnect_token: str | None = Query(default=None, max_length=64),
) -> None:
    """Real-time WebSocket endpoint for a 1v1 Typing Battle room."""
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if not is_valid_ws_origin(origin, host, settings.base_url, settings.keyvora_env):
        await websocket.close(code=1008, reason="Invalid WebSocket origin.")
        return

    if conn_manager.has_active_room(websocket):
        await websocket.close(code=1008, reason="One active room per connection.")
        return

    normalized_code = normalize_room_code(room_code)
    user_id, auth_name = _resolve_ws_user(websocket)
    requested_name = auth_name if auth_name else name

    await websocket.accept()

    if not is_valid_room_code_format(normalized_code):
        await websocket.send_json(
            {
                "type": "error",
                "code": "room_not_found",
                "message": "Invalid room code.",
            }
        )
        await websocket.close(code=1008)
        return

    room, slot, is_reconnect, err_code, err_msg = await room_manager.join_room(
        room_code=normalized_code,
        user_id=user_id,
        requested_name=requested_name,
        reconnect_token=reconnect_token,
    )
    if room is None or slot is None:
        await websocket.send_json(
            {
                "type": "error",
                "code": err_code or "join_error",
                "message": err_msg or "Unable to join room.",
            }
        )
        await websocket.close(code=1008)
        return

    conn_manager.register(room.room_code, slot.slot_id, websocket)

    last_rx = time.monotonic()
    explicit_leave = False

    async def heartbeat_loop() -> None:
        try:
            while True:
                await asyncio.sleep(20.0)
                if time.monotonic() - last_rx > 45.0:
                    await websocket.close(code=1001, reason="Heartbeat timeout")
                    return
                await websocket.send_json({"type": "ping", "ts": time.time()})
        except asyncio.CancelledError:
            return
        except Exception:
            return

    hb_task = asyncio.create_task(heartbeat_loop())

    try:
        # Send private snapshot (with `you` & `reconnect_token`) to the joining player
        await conn_manager.send_to_slot(
            room.room_code,
            slot.slot_id,
            room_manager.room_snapshot(room, for_slot_id=slot.slot_id),
        )
        # Notify room of join / reconnect
        if is_reconnect:
            await conn_manager.broadcast_room(
                room.room_code,
                {
                    "type": "opponent_reconnected",
                    "slot_id": slot.slot_id,
                    "display_name": slot.display_name,
                    "players": [p.public_dict() for p in room.players.values()],
                },
            )
        else:
            await conn_manager.broadcast_room(
                room.room_code, room_manager.room_snapshot(room)
            )

        while True:
            raw_text = await websocket.receive_text()
            last_rx = time.monotonic()
            try:
                msg = parse_ws_message(raw_text)
            except (ValueError, ValidationError):
                await conn_manager.send_to_slot(
                    room.room_code,
                    slot.slot_id,
                    {
                        "type": "error",
                        "code": "invalid_message",
                        "message": "Invalid or oversized WebSocket message.",
                    },
                )
                continue

            if isinstance(msg, WSPingMessage):
                await conn_manager.send_to_slot(
                    room.room_code, slot.slot_id, {"type": "pong", "ts": msg.ts}
                )
            elif isinstance(msg, WSPongMessage):
                continue
            elif isinstance(msg, WSReadyMessage):
                await room_manager.set_ready(room, slot.slot_id, msg.ready)
            elif isinstance(msg, WSProgressMessage):
                err = await room_manager.handle_progress(
                    room,
                    slot.slot_id,
                    typed_chars=msg.typed_chars,
                    correct_chars=msg.correct_chars,
                    error_chars=msg.error_chars,
                )
                if err is not None:
                    await conn_manager.send_to_slot(
                        room.room_code,
                        slot.slot_id,
                        {"type": "error", **err},
                    )
            elif isinstance(msg, WSRematchMessage):
                await room_manager.handle_rematch(room, slot.slot_id, msg.accept)
            elif isinstance(msg, WSLeaveMessage):
                explicit_leave = True
                await room_manager.leave_room(room, slot.slot_id)
                try:
                    await websocket.close(code=1000)
                except Exception:
                    pass
                break

    except WebSocketDisconnect:
        pass
    finally:
        hb_task.cancel()
        conn_manager.unregister(websocket)
        if not explicit_leave:
            await room_manager.handle_disconnect(room, slot.slot_id)
