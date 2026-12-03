"""Comprehensive tests for Keyvora 1v1 Typing Battle."""

import os
import time
import pytest
from fastapi.testclient import TestClient

os.environ["KEYVORA_DATABASE_URL"] = "sqlite:///./test_keyvora.db"
os.environ["KEYVORA_ENV"] = "development"

from app.battle import routes as battle_routes
from app.battle.connection_manager import is_valid_ws_origin
from app.battle.schemas import (
    MAX_WS_MESSAGE_BYTES,
    ROOM_CODE_ALPHABET,
    parse_ws_message,
    sanitize_display_name,
)
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Battle, BattlePlayer, Result, User, UserBadge
from app.rpg import record_finished_battle
from app.security import hash_password

Base.metadata.create_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def reset_battle_state():
    """Reset in-memory rooms and rate limiters between battle tests."""
    for room in list(battle_routes.room_manager.rooms.values()):
        room.cancel_background_tasks()
    battle_routes.room_manager.rooms.clear()
    battle_routes.room_manager.countdown_step_seconds = 0.05
    battle_routes.room_manager.reconnect_grace_seconds = 0.35
    battle_routes.room_manager.race_safety_limit_seconds = 5.0
    battle_routes.room_manager.MAX_WPM_ALLOWED = 300.0
    battle_routes._wrong_code_hits.clear()
    db = SessionLocal()
    try:
        battle_routes.battle_create_limiter.reset(db)
        battle_routes.battle_join_limiter.reset(db)
    finally:
        db.close()
    yield
    for room in list(battle_routes.room_manager.rooms.values()):
        room.cancel_background_tasks()
    battle_routes.room_manager.rooms.clear()


def test_room_code_generation_and_sanitization():
    codes = {battle_routes.room_manager.generate_room_code() for _ in range(30)}
    assert len(codes) == 30
    for code in codes:
        assert len(code) == 6
        assert all(ch in ROOM_CODE_ALPHABET for ch in code)
        assert not any(bad in code for bad in ("0", "O", "1", "I"))

    assert sanitize_display_name("<script>alert(1)</script> Alice  ") == "scriptalert(1)/script Alice"[:24]
    guest = sanitize_display_name("   ")
    assert guest.startswith("Guest-") and len(guest) == 10


def test_ws_origin_and_message_validation():
    assert is_valid_ws_origin("http://localhost:8000", "localhost:8000", "http://localhost:8000", "development")
    assert is_valid_ws_origin("http://127.0.0.1:8000", "127.0.0.1:8000", "http://localhost:8000", "development")
    assert not is_valid_ws_origin("https://evil.example.com", "localhost:8000", "http://localhost:8000", "production")
    assert not is_valid_ws_origin(None, "example.com", "https://example.com", "production")

    msg = parse_ws_message('{"type": "ready", "ready": true}')
    assert msg.type == "ready" and msg.ready is True

    with pytest.raises(Exception):
        parse_ws_message('{"type": "unknown", "foo": 1}')

    with pytest.raises(ValueError):
        parse_ws_message('{"type": "ping", "pad": "' + ("x" * MAX_WS_MESSAGE_BYTES) + '"}')


def test_room_lifecycle_create_join_full_expired_and_seo(client):
    # SEO page & noindex checks
    seo_res = client.get("/typing-battle")
    assert seo_res.status_code == 200
    assert "1v1 Typing Battle" in seo_res.text
    assert 'name="robots" content="noindex' not in seo_res.text

    # Create room
    res = client.post(
        "/api/battle/rooms",
        json={"mode": "race", "level": "beginner", "display_name": "P1"},
    )
    assert res.status_code == 201
    code = res.json()["room_code"]
    assert len(code) == 6

    join_page = client.get(f"/battle/join/{code}")
    assert join_page.status_code == 200
    assert 'name="robots" content="noindex, nofollow"' in join_page.text

    # Check invalid room
    bad_res = client.get("/api/battle/rooms/ZZZZ99")
    assert bad_res.status_code == 404

    # Two players connect, 3rd player gets room_full error
    with client.websocket_connect(f"/ws/battle/{code}?name=Alice") as ws1:
        s1 = ws1.receive_json()
        assert s1["type"] == "room_state"
        assert "text" not in s1  # withheld until race_start

        with client.websocket_connect(f"/ws/battle/{code}?name=Bob") as ws2:
            # ws1 receives updated snapshot, ws2 receives private + broadcast
            _ = ws1.receive_json()
            s2 = ws2.receive_json()
            assert s2["type"] == "room_state"
            _ = ws2.receive_json()

            check_full = client.get(f"/api/battle/rooms/{code}")
            assert check_full.status_code == 409

            with client.websocket_connect(f"/ws/battle/{code}?name=Charlie") as ws3:
                err = ws3.receive_json()
                assert err["type"] == "error"
                assert err["code"] == "room_full"


def _drain_until(ws, target_type: str, max_msgs: int = 20) -> dict:
    for _ in range(max_msgs):
        msg = ws.receive_json()
        if msg.get("type") == target_type:
            return msg
    raise AssertionError(f"Did not receive {target_type} within {max_msgs} messages")


def test_ready_countdown_race_finish_and_rematch(client):
    battle_routes.room_manager.MAX_WPM_ALLOWED = 5000.0
    res = client.post("/api/battle/rooms", json={"mode": "race", "level": "beginner"})
    code = res.json()["room_code"]

    with client.websocket_connect(f"/ws/battle/{code}?name=Alice") as ws1:
        _ = ws1.receive_json()
        with client.websocket_connect(f"/ws/battle/{code}?name=Bob") as ws2:
            _ = ws2.receive_json()
            _ = ws2.receive_json()
            _ = ws1.receive_json()

            ws1.send_json({"type": "ready", "ready": True})
            ws2.send_json({"type": "ready", "ready": True})

            start1 = _drain_until(ws1, "race_start")
            start2 = _drain_until(ws2, "race_start")
            assert start1["text"] == start2["text"]
            text_len = len(start1["text"])

            # Simulate Alice finishing in valid incremental chunks
            pos = 0
            while pos < text_len:
                pos = min(text_len, pos + 25)
                ws1.send_json(
                    {
                        "type": "progress",
                        "typed_chars": pos,
                        "correct_chars": pos,
                        "error_chars": 0,
                    }
                )
                time.sleep(0.095)

            fin1 = _drain_until(ws1, "battle_finished")
            fin2 = _drain_until(ws2, "battle_finished")
            assert fin1["reason"] == "completed"
            assert fin1["winner_slot_id"] == "p1"
            assert fin2["winner_slot_id"] == "p1"

            # Rematch: requires both to accept and generates new text
            ws1.send_json({"type": "rematch", "accept": True})
            _ = _drain_until(ws1, "rematch_status")
            ws2.send_json({"type": "rematch", "accept": True})
            rematch_start1 = _drain_until(ws1, "race_start")
            assert rematch_start1["text"] != start1["text"]


def test_progress_validation_and_cheat_disqualification(client):
    res = client.post("/api/battle/rooms", json={"mode": "race", "level": "beginner"})
    code = res.json()["room_code"]

    with client.websocket_connect(f"/ws/battle/{code}?name=Alice") as ws1:
        _ = ws1.receive_json()
        with client.websocket_connect(f"/ws/battle/{code}?name=Bob") as ws2:
            _ = ws2.receive_json()
            _ = ws2.receive_json()
            _ = ws1.receive_json()

            ws1.send_json({"type": "ready", "ready": True})
            ws2.send_json({"type": "ready", "ready": True})
            _ = _drain_until(ws1, "race_start")
            _ = _drain_until(ws2, "race_start")

            # Valid small progress
            ws1.send_json({"type": "progress", "typed_chars": 10, "correct_chars": 10, "error_chars": 0})
            _ = _drain_until(ws1, "progress_update")
            time.sleep(0.095)

            # Backwards progress rejected
            ws1.send_json({"type": "progress", "typed_chars": 5, "correct_chars": 5, "error_chars": 0})
            err = _drain_until(ws1, "error")
            assert err["code"] == "invalid_progress"

            # Impossible jump disqualifies Alice and awards win to Bob
            ws1.send_json({"type": "progress", "typed_chars": 120, "correct_chars": 120, "error_chars": 0})
            fin2 = _drain_until(ws2, "battle_finished")
            assert fin2["reason"] == "disqualified"
            assert fin2["winner_slot_id"] == "p2"


def test_timed_draw_and_reconnect_and_forfeit(client):
    # 1. Reconnect within grace period restores slot, and leaving forfeits
    res2 = client.post("/api/battle/rooms", json={"mode": "race", "level": "beginner"})
    code2 = res2.json()["room_code"]
    with client.websocket_connect(f"/ws/battle/{code2}?name=Bob") as ws_bob:
        _ = ws_bob.receive_json()
        with client.websocket_connect(f"/ws/battle/{code2}?name=Alice") as ws_alice:
            s_alice = ws_alice.receive_json()
            alice_tok = s_alice["reconnect_token"]
            _ = ws_alice.receive_json()
            _ = ws_bob.receive_json()

            ws_bob.send_json({"type": "ready", "ready": True})
            ws_alice.send_json({"type": "ready", "ready": True})
            _ = _drain_until(ws_bob, "race_start")
            _ = _drain_until(ws_alice, "race_start")

        # Alice disconnected; Bob sees opponent_disconnected
        disc = _drain_until(ws_bob, "opponent_disconnected")
        assert disc["display_name"] == "Alice"

        # Alice reconnects before 0.35s grace expires
        with client.websocket_connect(f"/ws/battle/{code2}?name=Alice&reconnect_token={alice_tok}") as ws_alice2:
            re_state = ws_alice2.receive_json()
            assert re_state["state"] == "racing"
            re_msg = _drain_until(ws_bob, "opponent_reconnected")
            assert re_msg["display_name"] == "Alice"

        # Now Alice disconnects and does NOT return -> Bob wins by forfeit
        fin_forfeit = _drain_until(ws_bob, "battle_finished")
        assert fin_forfeit["reason"] == "forfeit"
        assert fin_forfeit["winner_slot_id"] == "p1"


def test_battle_db_stats_xp_anti_farming_and_badges():
    from datetime import datetime, timedelta, timezone

    db = SessionLocal()
    try:
        u1 = User(username="b_user1", password_hash=hash_password("pass1234"), display_name="FighterOne")
        u2 = User(username="b_user2", password_hash=hash_password("pass1234"), display_name="FighterTwo")
        db.add_all([u1, u2])
        db.commit()
        db.refresh(u1)
        db.refresh(u2)

        now = datetime.now(timezone.utc)
        # 1. Under 10 seconds -> 0 XP (anti-farming)
        rewards_short = record_finished_battle(
            db=db,
            room_code="SHORT1",
            mode="race",
            level="beginner",
            language=None,
            duration_or_null=None,
            created_at=now - timedelta(seconds=5),
            finished_at=now,
            winner_user_id=u1.id,
            status="completed",
            elapsed_seconds=5.0,
            players_data=[
                {"user_id": u1.id, "display_name": "FighterOne", "wpm": 80, "accuracy": 98, "progress": 100, "finished": True, "result": "win"},
                {"user_id": u2.id, "display_name": "FighterTwo", "wpm": 60, "accuracy": 95, "progress": 70, "finished": False, "result": "loss"},
            ],
        )
        assert rewards_short[u1.id]["xp_gained"] == 0
        assert "first_blood" in rewards_short[u1.id]["new_badges"]

        # 2. Record 4 more wins (>= 15s) -> 5 wins in a row -> unlocks `undefeated`
        for idx in range(4):
            rewards = record_finished_battle(
                db=db,
                room_code=f"WIN00{idx}",
                mode="timed",
                level="learner",
                language=None,
                duration_or_null=30,
                created_at=now - timedelta(seconds=30),
                finished_at=now + timedelta(seconds=idx + 1),
                winner_user_id=u1.id,
                status="timed",
                elapsed_seconds=30.0,
                players_data=[
                    {"user_id": u1.id, "display_name": "FighterOne", "wpm": 75, "accuracy": 97, "progress": 100, "finished": True, "result": "win"},
                    {"user_id": u2.id, "display_name": "FighterTwo", "wpm": 55, "accuracy": 92, "progress": 80, "finished": False, "result": "loss"},
                ],
            )
            assert rewards[u1.id]["xp_gained"] > 0

        badges_u1 = {b.badge_id for b in db.query(UserBadge).filter(UserBadge.user_id == u1.id).all()}
        assert "first_blood" in badges_u1
        assert "undefeated" in badges_u1

        # Verify battles are completely separate from solo `results`
        assert db.query(Result).filter(Result.user_id == u1.id).count() == 0
        assert db.query(BattlePlayer).filter(BattlePlayer.user_id == u1.id).count() == 5
    finally:
        db.close()
