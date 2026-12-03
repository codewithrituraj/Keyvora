"""Authoritative in-memory RoomManager for 1v1 Typing Battle (single-process design)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import secrets
import time
from typing import Any, Literal

from app.battle.connection_manager import ConnectionManager
from app.battle.schemas import (
    ROOM_CODE_ALPHABET,
    ROOM_CODE_LENGTH,
    sanitize_display_name,
)
from app.calculations import calculate_accuracy, calculate_wpm
from app.config import settings
from app.database import SessionLocal
from app.dev_service import get_shuffled_snippets
from app.rpg import record_finished_battle
from app.word_service import get_shuffled_words

RoomState = Literal["lobby", "countdown", "racing", "finished"]


@dataclass
class PlayerSlot:
    """State for a single player inside a BattleRoom."""

    slot_id: str
    reconnect_token: str
    user_id: int | None
    display_name: str
    ready: bool = False
    connected: bool = False
    disconnected_at: float | None = None
    typed_chars: int = 0
    correct_chars: int = 0
    error_chars: int = 0
    progress: float = 0.0
    wpm: float = 0.0
    accuracy: float = 100.0
    finished: bool = False
    finished_at: float | None = None
    disqualified: bool = False
    disqualify_reason: str | None = None
    rematch_accepted: bool = False
    last_progress_at: float = 0.0
    last_typed_chars: int = 0

    def reset_for_round(self) -> None:
        self.ready = False
        self.typed_chars = 0
        self.correct_chars = 0
        self.error_chars = 0
        self.progress = 0.0
        self.wpm = 0.0
        self.accuracy = 100.0
        self.finished = False
        self.finished_at = None
        self.disqualified = False
        self.disqualify_reason = None
        self.rematch_accepted = False
        self.last_progress_at = 0.0
        self.last_typed_chars = 0

    def public_dict(self) -> dict[str, Any]:
        return {
            "slot_id": self.slot_id,
            "display_name": self.display_name,
            "is_guest": self.user_id is None,
            "ready": self.ready,
            "connected": self.connected,
            "progress": round(self.progress, 1),
            "wpm": round(self.wpm, 1),
            "accuracy": round(self.accuracy, 1),
            "finished": self.finished,
            "disqualified": self.disqualified,
            "rematch_accepted": self.rematch_accepted,
        }


@dataclass
class BattleRoom:
    """Authoritative state for a private 1v1 typing battle room."""

    room_code: str
    mode: Literal["race", "timed"]
    level: Literal["beginner", "learner", "master", "developer"]
    language: str | None
    duration: int | None
    text: str
    created_at_mono: float = field(default_factory=time.monotonic)
    created_at_utc: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_activity_mono: float = field(default_factory=time.monotonic)
    state: RoomState = "lobby"
    race_started_mono: float | None = None
    race_started_utc: datetime | None = None
    finished_at_utc: datetime | None = None
    players: dict[str, PlayerSlot] = field(default_factory=dict)
    winner_slot_id: str | None = None
    finish_reason: str | None = None
    saved_to_db: bool = False
    countdown_task: asyncio.Task | None = None
    race_timer_task: asyncio.Task | None = None
    reconnect_tasks: dict[str, asyncio.Task] = field(default_factory=dict)

    def touch(self) -> None:
        self.last_activity_mono = time.monotonic()

    def connected_count(self) -> int:
        return sum(1 for p in self.players.values() if p.connected)

    def cancel_background_tasks(self) -> None:
        try:
            current = asyncio.current_task()
        except RuntimeError:
            current = None
        if self.countdown_task and not self.countdown_task.done() and self.countdown_task is not current:
            self.countdown_task.cancel()
        self.countdown_task = None
        if self.race_timer_task and not self.race_timer_task.done() and self.race_timer_task is not current:
            self.race_timer_task.cancel()
        self.race_timer_task = None
        for task in list(self.reconnect_tasks.values()):
            if task and not task.done() and task is not current:
                task.cancel()
        self.reconnect_tasks.clear()


class RoomManager:
    """Manages in-memory BattleRooms, validation, timers, and authoritative outcomes."""

    MAX_PLAYERS = 2
    MAX_WPM_ALLOWED = 300.0
    MIN_RACE_FINISH_ACCURACY = 90.0
    PROGRESS_MIN_INTERVAL_SEC = 0.085  # ~10 updates/sec throttle

    def __init__(
        self,
        conn_manager: ConnectionManager,
        countdown_step_seconds: float = 1.0,
        reconnect_grace_seconds: float = 15.0,
        race_safety_limit_seconds: float = 180.0,
        empty_room_ttl_seconds: float = 600.0,
        unused_room_ttl_seconds: float = 900.0,
    ) -> None:
        self.conn_manager = conn_manager
        self.rooms: dict[str, BattleRoom] = {}
        self.countdown_step_seconds = countdown_step_seconds
        self.reconnect_grace_seconds = reconnect_grace_seconds
        self.race_safety_limit_seconds = race_safety_limit_seconds
        self.empty_room_ttl_seconds = empty_room_ttl_seconds
        self.unused_room_ttl_seconds = unused_room_ttl_seconds

    def generate_room_code(self) -> str:
        """Generate a unique 6-character code without confusing 0/O/1/I characters."""
        for _ in range(50):
            code = "".join(
                secrets.choice(ROOM_CODE_ALPHABET) for _ in range(ROOM_CODE_LENGTH)
            )
            if code not in self.rooms:
                return code
        raise RuntimeError("Could not allocate unique room code.")

    @staticmethod
    def generate_passage(
        mode: Literal["race", "timed"],
        level: Literal["beginner", "learner", "master", "developer"],
        language: str | None,
    ) -> str:
        """Generate authoritative server-side typing text for a battle."""
        if level == "developer":
            lang = language or "python"
            snippet_count = 3 if mode == "race" else 6
            snippets = get_shuffled_snippets(lang, count=snippet_count)
            # Collapse multi-newlines slightly and normalize to single spaces/lines
            joined = " ".join(" ".join(s.split()) for s in snippets)
            if mode == "race":
                words = joined.split()[:50]
                return " ".join(words)
            return joined

        word_count = 50 if mode == "race" else 220
        words = get_shuffled_words(level=level, count=word_count)
        return " ".join(words)

    def purge_expired_rooms(self) -> None:
        """Remove empty rooms after 10 min inactivity and unused rooms after 15 min."""
        now = time.monotonic()
        to_delete: list[str] = []
        for code, room in self.rooms.items():
            idle = now - room.last_activity_mono
            age = now - room.created_at_mono
            if room.connected_count() == 0 and idle >= self.empty_room_ttl_seconds:
                to_delete.append(code)
            elif room.state == "lobby" and age >= self.unused_room_ttl_seconds and idle >= self.unused_room_ttl_seconds:
                to_delete.append(code)
        for code in to_delete:
            room = self.rooms.pop(code, None)
            if room:
                room.cancel_background_tasks()

    def create_room(
        self,
        mode: Literal["race", "timed"] = "race",
        level: Literal["beginner", "learner", "master", "developer"] = "beginner",
        language: str | None = None,
        duration: int | None = None,
    ) -> BattleRoom:
        """Create and store a new BattleRoom."""
        self.purge_expired_rooms()
        code = self.generate_room_code()
        resolved_duration = None if mode == "race" else (duration or 60)
        text = self.generate_passage(mode=mode, level=level, language=language)
        room = BattleRoom(
            room_code=code,
            mode=mode,
            level=level,
            language=language if level == "developer" else None,
            duration=resolved_duration,
            text=text,
        )
        self.rooms[code] = room
        return room

    def get_room(self, room_code: str) -> BattleRoom | None:
        self.purge_expired_rooms()
        return self.rooms.get(room_code.upper())

    def check_joinable(
        self,
        room_code: str,
        reconnect_token: str | None = None,
        user_id: int | None = None,
    ) -> tuple[BattleRoom | None, str | None, str | None]:
        """
        Return (room, error_code, error_message) for a room join/check request.
        Allows matching disconnected players to reconnect mid-race.
        """
        room = self.get_room(room_code)
        if room is None:
            return None, "room_not_found", "Room not found or expired."

        if self._find_reconnect_slot(room, reconnect_token, user_id) is not None:
            return room, None, None

        if len(room.players) >= self.MAX_PLAYERS:
            return None, "room_full", "This battle room is already full (2/2 players)."

        if room.state != "lobby":
            return None, "already_started", "This battle has already started."

        return room, None, None

    @staticmethod
    def _find_reconnect_slot(
        room: BattleRoom,
        reconnect_token: str | None,
        user_id: int | None,
    ) -> PlayerSlot | None:
        if reconnect_token:
            for slot in room.players.values():
                if slot.reconnect_token == reconnect_token:
                    return slot
        if user_id is not None:
            for slot in room.players.values():
                if slot.user_id == user_id and not slot.connected:
                    return slot
        return None

    async def join_room(
        self,
        room_code: str,
        user_id: int | None,
        requested_name: str | None,
        reconnect_token: str | None,
    ) -> tuple[BattleRoom | None, PlayerSlot | None, bool, str | None, str | None]:
        """
        Join or reconnect to a room.
        Returns (room, slot, is_reconnect, error_code, error_message).
        """
        room, err_code, err_msg = self.check_joinable(
            room_code, reconnect_token=reconnect_token, user_id=user_id
        )
        if room is None:
            return None, None, False, err_code, err_msg

        room.touch()
        existing = self._find_reconnect_slot(room, reconnect_token, user_id)
        if existing is not None:
            existing.connected = True
            existing.disconnected_at = None
            task = room.reconnect_tasks.pop(existing.slot_id, None)
            if task and not task.done():
                task.cancel()
            return room, existing, True, None, None

        slot_id = "p1" if "p1" not in room.players else "p2"
        token = secrets.token_urlsafe(16)
        display_name = sanitize_display_name(requested_name)
        slot = PlayerSlot(
            slot_id=slot_id,
            reconnect_token=token,
            user_id=user_id,
            display_name=display_name,
            connected=True,
        )
        room.players[slot_id] = slot
        return room, slot, False, None, None

    def room_snapshot(self, room: BattleRoom, for_slot_id: str | None = None) -> dict[str, Any]:
        """Build a safe state snapshot (withholding passage text until racing/finished)."""
        players_list = [p.public_dict() for p in room.players.values()]
        payload: dict[str, Any] = {
            "type": "room_state",
            "room_code": room.room_code,
            "mode": room.mode,
            "level": room.level,
            "language": room.language,
            "duration": room.duration,
            "state": room.state,
            "players": players_list,
            "text_length": len(room.text),
        }
        if for_slot_id is not None and for_slot_id in room.players:
            payload["you"] = for_slot_id
            payload["reconnect_token"] = room.players[for_slot_id].reconnect_token
        if room.state in ("racing", "finished"):
            payload["text"] = room.text
            if room.race_started_mono is not None:
                payload["elapsed_seconds"] = round(
                    max(0.0, time.monotonic() - room.race_started_mono), 2
                )
        return payload

    async def set_ready(self, room: BattleRoom, slot_id: str, ready: bool) -> None:
        if room.state != "lobby":
            return
        slot = room.players.get(slot_id)
        if not slot:
            return
        room.touch()
        slot.ready = bool(ready)
        await self.conn_manager.broadcast_room(
            room.room_code, self.room_snapshot(room)
        )
        if (
            len(room.players) == self.MAX_PLAYERS
            and all(p.ready and p.connected for p in room.players.values())
        ):
            await self._start_countdown(room)

    async def _start_countdown(self, room: BattleRoom) -> None:
        if room.countdown_task and not room.countdown_task.done():
            return
        room.state = "countdown"
        room.touch()
        room.countdown_task = asyncio.create_task(self._run_countdown(room))

    async def _run_countdown(self, room: BattleRoom) -> None:
        try:
            for sec in (3, 2, 1):
                if room.state != "countdown":
                    return
                await self.conn_manager.broadcast_room(
                    room.room_code,
                    {"type": "countdown", "seconds": sec},
                )
                await asyncio.sleep(self.countdown_step_seconds)

            if room.state != "countdown" or len(room.players) < self.MAX_PLAYERS:
                return

            room.state = "racing"
            room.race_started_mono = time.monotonic()
            room.race_started_utc = datetime.now(timezone.utc)
            room.saved_to_db = False
            room.touch()

            await self.conn_manager.broadcast_room(
                room.room_code,
                {
                    "type": "race_start",
                    "text": room.text,
                    "mode": room.mode,
                    "level": room.level,
                    "language": room.language,
                    "duration": room.duration,
                    "started_at": room.race_started_utc.isoformat(),
                },
            )

            limit = (
                float(room.duration)
                if room.mode == "timed" and room.duration
                else self.race_safety_limit_seconds
            )
            room.race_timer_task = asyncio.create_task(
                self._run_race_timer(room, limit)
            )
        except asyncio.CancelledError:
            return

    async def _run_race_timer(self, room: BattleRoom, limit_seconds: float) -> None:
        try:
            await asyncio.sleep(limit_seconds)
            if room.state == "racing":
                reason = "timed" if room.mode == "timed" else "timeout"
                await self._finalize_by_score(room, reason=reason)
        except asyncio.CancelledError:
            return

    async def handle_progress(
        self,
        room: BattleRoom,
        slot_id: str,
        typed_chars: int,
        correct_chars: int,
        error_chars: int,
    ) -> dict[str, str] | None:
        """
        Validate and apply a player's progress update during a race.
        Returns an error dict if rejected, or None on success.
        """
        if room.state != "racing" or room.race_started_mono is None:
            return {"code": "not_racing", "message": "Race is not active."}

        slot = room.players.get(slot_id)
        if not slot or slot.finished or slot.disqualified:
            return None

        now = time.monotonic()
        is_completing = correct_chars >= len(room.text)
        if (
            not is_completing
            and slot.last_progress_at > 0
            and (now - slot.last_progress_at) < self.PROGRESS_MIN_INTERVAL_SEC
        ):
            # Throttle excess updates silently
            return None

        # Bounds and monotonic forward-only checks
        if typed_chars > len(room.text) or correct_chars > typed_chars:
            return {"code": "invalid_progress", "message": "Invalid character counts."}

        if (
            typed_chars < slot.typed_chars
            or correct_chars < slot.correct_chars
            or error_chars < slot.error_chars
        ):
            return {
                "code": "invalid_progress",
                "message": "Progress can only move forward.",
            }

        # Impossible jump check
        dt = max(0.05, now - (slot.last_progress_at or room.race_started_mono))
        delta_typed = typed_chars - slot.last_typed_chars
        if delta_typed > max(45, int(dt * 50)):
            slot.disqualified = True
            slot.disqualify_reason = "Disqualified: impossible typing jump detected."
            await self._finalize_disqualification(room, disqualified_slot_id=slot_id)
            return {"code": "disqualified", "message": slot.disqualify_reason}

        elapsed = max(0.25, now - room.race_started_mono)
        wpm = calculate_wpm(correct_chars, elapsed)
        total_keystrokes = correct_chars + error_chars
        accuracy = calculate_accuracy(correct_chars, total_keystrokes)

        # Implausible speed anti-cheat (>300 WPM after initial 1.5s & >=15 chars)
        if elapsed >= 1.5 and correct_chars >= 15 and wpm > self.MAX_WPM_ALLOWED:
            slot.disqualified = True
            slot.disqualify_reason = (
                "Disqualified: implausible typing speed detected (above 300 WPM)."
            )
            await self._finalize_disqualification(room, disqualified_slot_id=slot_id)
            return {"code": "disqualified", "message": slot.disqualify_reason}

        slot.typed_chars = typed_chars
        slot.correct_chars = correct_chars
        slot.error_chars = error_chars
        slot.wpm = wpm
        slot.accuracy = accuracy
        slot.progress = (
            min(100.0, (correct_chars / len(room.text)) * 100.0) if room.text else 100.0
        )
        slot.last_progress_at = now
        slot.last_typed_chars = typed_chars
        room.touch()

        await self.conn_manager.broadcast_room(
            room.room_code,
            {
                "type": "progress_update",
                "players": [p.public_dict() for p in room.players.values()],
                "elapsed_seconds": round(elapsed, 1),
            },
        )

        # Check race-mode completion
        if room.mode == "race" and correct_chars >= len(room.text):
            slot.finished = True
            slot.finished_at = now
            if accuracy >= self.MIN_RACE_FINISH_ACCURACY:
                await self._finalize_winner(
                    room, winner_slot_id=slot_id, reason="completed"
                )
            else:
                await self.conn_manager.send_to_slot(
                    room.room_code,
                    slot_id,
                    {
                        "type": "info",
                        "message": "Passage completed below 90% accuracy. Waiting for opponent or timer.",
                    },
                )
                if all(p.finished or p.disqualified for p in room.players.values()):
                    await self._finalize_by_score(room, reason="completed")

        return None

    async def handle_disconnect(self, room: BattleRoom, slot_id: str) -> None:
        """Handle unexpected socket disconnect: hold slot 15s during race, or remove in lobby."""
        slot = room.players.get(slot_id)
        if not slot:
            return
        slot.connected = False
        slot.disconnected_at = time.monotonic()
        room.touch()

        if room.state in ("lobby", "countdown"):
            await self.leave_room(room, slot_id)
            return

        if room.state == "racing":
            await self.conn_manager.broadcast_room(
                room.room_code,
                {
                    "type": "opponent_disconnected",
                    "slot_id": slot_id,
                    "display_name": slot.display_name,
                    "grace_seconds": int(self.reconnect_grace_seconds),
                },
            )
            task = room.reconnect_tasks.get(slot_id)
            if task and not task.done():
                task.cancel()
            room.reconnect_tasks[slot_id] = asyncio.create_task(
                self._wait_for_reconnect(room, slot_id)
            )
            return

        if room.state == "finished":
            await self.conn_manager.broadcast_room(
                room.room_code, self.room_snapshot(room)
            )

    async def _wait_for_reconnect(self, room: BattleRoom, slot_id: str) -> None:
        try:
            await asyncio.sleep(self.reconnect_grace_seconds)
            slot = room.players.get(slot_id)
            if room.state == "racing" and slot and not slot.connected:
                other = next(
                    (p for sid, p in room.players.items() if sid != slot_id),
                    None,
                )
                winner_id = other.slot_id if other else None
                await self._finalize_winner(
                    room,
                    winner_slot_id=winner_id,
                    reason="forfeit",
                    forfeit_slot_id=slot_id,
                )
        except asyncio.CancelledError:
            return

    async def leave_room(self, room: BattleRoom, slot_id: str) -> None:
        """Explicitly leave a room (or remove on lobby disconnect)."""
        slot = room.players.get(slot_id)
        if not slot:
            return
        room.touch()

        if room.state == "racing":
            other = next(
                (p for sid, p in room.players.items() if sid != slot_id),
                None,
            )
            winner_id = other.slot_id if other else None
            await self._finalize_winner(
                room,
                winner_slot_id=winner_id,
                reason="forfeit",
                forfeit_slot_id=slot_id,
            )
            return

        # Lobby, countdown, or finished: remove player & notify remaining
        room.players.pop(slot_id, None)
        if room.state == "countdown":
            if room.countdown_task and not room.countdown_task.done():
                room.countdown_task.cancel()
            room.countdown_task = None
            room.state = "lobby"

        for p in room.players.values():
            p.ready = False
            p.rematch_accepted = False

        await self.conn_manager.broadcast_room(
            room.room_code,
            {
                "type": "opponent_left",
                "display_name": slot.display_name,
            },
        )
        await self.conn_manager.broadcast_room(
            room.room_code, self.room_snapshot(room)
        )

    async def handle_rematch(self, room: BattleRoom, slot_id: str, accept: bool) -> None:
        if room.state != "finished":
            return
        slot = room.players.get(slot_id)
        if not slot:
            return
        room.touch()
        slot.rematch_accepted = bool(accept)

        await self.conn_manager.broadcast_room(
            room.room_code,
            {
                "type": "rematch_status",
                "players": [p.public_dict() for p in room.players.values()],
            },
        )

        if (
            len(room.players) == self.MAX_PLAYERS
            and all(p.rematch_accepted and p.connected for p in room.players.values())
        ):
            room.text = self.generate_passage(
                mode=room.mode, level=room.level, language=room.language
            )
            room.winner_slot_id = None
            room.finish_reason = None
            room.saved_to_db = False
            room.race_started_mono = None
            room.race_started_utc = None
            room.finished_at_utc = None
            for p in room.players.values():
                p.reset_for_round()
            await self._start_countdown(room)

    async def _finalize_disqualification(
        self, room: BattleRoom, disqualified_slot_id: str
    ) -> None:
        other = next(
            (p for sid, p in room.players.items() if sid != disqualified_slot_id),
            None,
        )
        winner_id = other.slot_id if other and not other.disqualified else None
        await self._finalize_winner(
            room,
            winner_slot_id=winner_id,
            reason="disqualified",
            forfeit_slot_id=disqualified_slot_id,
        )

    async def _finalize_by_score(self, room: BattleRoom, reason: str) -> None:
        eligible = [p for p in room.players.values() if not p.disqualified]
        if len(eligible) == 2:
            s0 = eligible[0].wpm * eligible[0].accuracy
            s1 = eligible[1].wpm * eligible[1].accuracy
            if abs(s0 - s1) < 0.01:
                await self._finalize_winner(room, winner_slot_id=None, reason="draw")
                return
            winner = eligible[0] if s0 > s1 else eligible[1]
            await self._finalize_winner(
                room, winner_slot_id=winner.slot_id, reason=reason
            )
            return
        if len(eligible) == 1:
            await self._finalize_winner(
                room, winner_slot_id=eligible[0].slot_id, reason=reason
            )
            return
        await self._finalize_winner(room, winner_slot_id=None, reason="draw")

    async def _finalize_winner(
        self,
        room: BattleRoom,
        winner_slot_id: str | None,
        reason: str,
        forfeit_slot_id: str | None = None,
    ) -> None:
        if room.state == "finished":
            return
        room.state = "finished"
        room.winner_slot_id = winner_slot_id
        room.finish_reason = reason
        room.finished_at_utc = datetime.now(timezone.utc)
        room.cancel_background_tasks()

        elapsed = (
            max(0.0, time.monotonic() - room.race_started_mono)
            if room.race_started_mono is not None
            else 0.0
        )

        # Recompute final WPM at finish time for fairness
        for p in room.players.values():
            if elapsed > 0 and p.correct_chars > 0 and not p.finished:
                p.wpm = calculate_wpm(p.correct_chars, elapsed)

        players_payload = []
        players_db_data = []
        winner_user_id: int | None = None

        for p in room.players.values():
            if reason == "draw" or winner_slot_id is None:
                res_str = "draw"
            elif p.slot_id == forfeit_slot_id:
                res_str = "forfeit" if reason == "forfeit" else "loss"
            elif p.slot_id == winner_slot_id:
                res_str = "win"
                winner_user_id = p.user_id
            else:
                res_str = "loss"

            p_dict = p.public_dict()
            p_dict["result"] = res_str
            p_dict["disqualify_reason"] = p.disqualify_reason
            players_payload.append(p_dict)

            players_db_data.append(
                {
                    "user_id": p.user_id,
                    "display_name": p.display_name,
                    "wpm": p.wpm,
                    "accuracy": p.accuracy,
                    "progress": p.progress,
                    "finished": p.finished,
                    "result": res_str,
                    "disqualified": p.disqualified,
                }
            )

        rewards_by_user: dict[int, dict] = {}
        if settings.keyvora_enable_db and not room.saved_to_db:
            room.saved_to_db = True
            db = SessionLocal()
            try:
                rewards_by_user = record_finished_battle(
                    db=db,
                    room_code=room.room_code,
                    mode=room.mode,
                    level=room.level,
                    language=room.language,
                    duration_or_null=room.duration,
                    created_at=room.created_at_utc,
                    finished_at=room.finished_at_utc,
                    winner_user_id=winner_user_id,
                    status=reason,
                    elapsed_seconds=elapsed,
                    players_data=players_db_data,
                )
            except Exception as exc:
                db.rollback()
                print(f"[Keyvora] Warning: could not persist battle: {exc}")
            finally:
                db.close()

        for p in room.players.values():
            msg = {
                "type": "battle_finished",
                "winner_slot_id": winner_slot_id,
                "reason": reason,
                "elapsed_seconds": round(elapsed, 2),
                "players": players_payload,
                "rewards": rewards_by_user.get(p.user_id) if p.user_id else None,
            }
            await self.conn_manager.send_to_slot(room.room_code, p.slot_id, msg)
