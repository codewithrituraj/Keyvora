"""Automated tests for Keyvora calculations, word datasets, API, and SEO routes."""

import pytest
from fastapi.testclient import TestClient

from app.calculations import (
    calculate_accuracy,
    calculate_consistency,
    calculate_raw_wpm,
    calculate_wpm,
)
from app.main import app
from app.word_service import load_word_list


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_wpm_and_raw_wpm_calculations() -> None:
    assert calculate_wpm(300, 60) == 60.0
    assert calculate_wpm(0, 60) == 0.0
    assert calculate_wpm(100, 0) == 0.0
    assert calculate_raw_wpm(350, 60) == 70.0


def test_accuracy_and_consistency_calculations() -> None:
    assert calculate_accuracy(95, 100) == 95.0
    assert calculate_accuracy(0, 0) == 100.0
    assert calculate_consistency([60, 60, 60, 60]) == 100.0
    assert 0.0 <= calculate_consistency([40, 80, 50, 70]) < 100.0
    assert calculate_consistency([]) == 0.0


def test_word_datasets_meet_minimum_counts() -> None:
    for level in ("beginner", "learner", "master"):
        words = load_word_list(level)
        assert len(words) >= 500, f"{level} must have at least 500 words"

    beginner_words = load_word_list("beginner")
    assert all(2 <= len(w) <= 5 and w.islower() and w.isalpha() for w in beginner_words)


def test_api_health(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"


def test_api_words_no_consecutive_repeats(client: TestClient) -> None:
    for level in ("beginner", "learner", "master"):
        res = client.get(f"/api/words?level={level}&count=200")
        assert res.status_code == 200
        words = res.json()["words"]
        assert len(words) == 200
        for i in range(1, len(words)):
            assert words[i] != words[i - 1]


def test_api_words_rejects_invalid_level(client: TestClient) -> None:
    res = client.get("/api/words?level=expert&count=50")
    assert res.status_code == 422


def test_api_results_valid_and_rejects_above_300(client: TestClient) -> None:
    valid_payload = {
        "level": "beginner",
        "duration": 60,
        "wpm": 65.5,
        "raw_wpm": 70.0,
        "accuracy": 96.4,
        "consistency": 88.2,
        "correct_chars": 327,
        "incorrect_chars": 12,
        "extra_chars": 2,
        "missed_chars": 0,
    }
    for valid_dur in (15, 30, 45, 60, 300):
        ok_payload = {**valid_payload, "duration": valid_dur}
        res = client.post("/api/results", json=ok_payload)
        assert res.status_code == 201
        assert res.json()["duration"] == valid_dur

    # Reject unsupported durations and > 300 seconds
    for bad_duration in (10, 20, 50, 301, 360, 600):
        bad_payload = {**valid_payload, "duration": bad_duration}
        bad_res = client.post("/api/results", json=bad_payload)
        assert bad_res.status_code == 422


def test_seo_pages_and_sitemap(client: TestClient) -> None:
    paths = [
        "/",
        "/typing-test",
        "/beginner-typing-test",
        "/learner-typing-test",
        "/master-typing-test",
        "/5-minute-typing-test",
        "/custom-text-typing-test",
        "/about",
        "/how-wpm-is-calculated",
    ]
    titles = set()
    for path in paths:
        res = client.get(path)
        assert res.status_code == 200, f"Failed on {path}"
        html = res.text
        assert "<h1" in html
        assert 'rel="canonical"' in html
        assert 'application/ld+json' in html
        start = html.index("<title>") + 7
        end = html.index("</title>")
        titles.add(html[start:end])

    assert len(titles) == len(paths), "Each SEO page must have a unique <title>"

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert "/5-minute-typing-test" in sitemap.text

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Sitemap:" in robots.text

    not_found = client.get("/non-existent-page-xyz")
    assert not_found.status_code == 404
    assert "404" in not_found.text


# ---------------------------------------------------------------------------
# Part 2 Tests: Auth, RPG, Streak, Heatmap, Guest Merge & Developer Mode
# ---------------------------------------------------------------------------


def test_xp_and_streak_logic() -> None:
    from app.rpg import calculate_xp_award, level_from_xp, update_streak

    # Anti-farming: < 20 correct chars earns 0 XP
    assert calculate_xp_award(80, 98, "master", 60, 10) == 0
    # Master / Developer give more XP than Beginner
    b_xp = calculate_xp_award(60, 95, "beginner", 60, 300)
    m_xp = calculate_xp_award(60, 95, "master", 60, 300)
    d_xp = calculate_xp_award(60, 95, "developer", 60, 300)
    assert d_xp > m_xp > b_xp > 0
    # Cap at 600 XP
    assert calculate_xp_award(500, 100, "developer", 300, 2000) <= 600

    lvl, floor_xp, next_xp = level_from_xp(150)
    assert lvl == 2 and floor_xp == 100 and next_xp == 300

    # Streak transitions
    assert update_streak(0, None, "2026-11-30") == (1, "2026-11-30")
    assert update_streak(3, "2026-11-30", "2026-11-30") == (3, "2026-11-30")
    assert update_streak(3, "2026-11-29", "2026-11-30") == (4, "2026-11-30")
    assert update_streak(5, "2026-11-25", "2026-11-30") == (1, "2026-11-30")


def test_password_hashing() -> None:
    from app.security import hash_password, verify_password

    hashed = hash_password("s3cretPass!")
    assert hashed != "s3cretPass!"
    assert verify_password("s3cretPass!", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_dev_snippets_all_languages(client: TestClient) -> None:
    from app.config import ALLOWED_DEV_LANGUAGES
    from app.dev_service import load_dev_snippets

    for lang in ALLOWED_DEV_LANGUAGES:
        assert len(load_dev_snippets(lang)) >= 30
        res = client.get(f"/api/dev-snippets?language={lang}&count=10")
        assert res.status_code == 200
        assert len(res.json()["snippets"]) == 10


def test_google_unconfigured_fallback(client: TestClient, monkeypatch) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    res = client.get("/auth/google/login", follow_redirects=False)
    assert res.status_code == 302
    assert "auth_error=google_not_configured" in res.headers["location"]


def test_auth_signup_login_merge_and_progress(client: TestClient) -> None:
    import uuid
    from app.security import auth_rate_limiter

    auth_rate_limiter.reset()
    me = client.get("/api/me").json()
    csrf = me["csrf_token"]
    uname = f"typist_{uuid.uuid4().hex[:8]}"

    # Missing CSRF rejected
    bad_csrf = client.post(
        "/auth/signup",
        json={"username": uname, "password": "password123", "csrf_token": "wrong-token"},
    )
    assert bad_csrf.status_code == 403

    # Signup succeeds
    signup_res = client.post(
        "/auth/signup",
        json={"username": uname, "password": "password123", "csrf_token": csrf},
    )
    assert signup_res.status_code == 201
    assert signup_res.json()["authenticated"] is True

    # Guest merge (idempotent)
    guest_payload = {
        "results": [
            {
                "level": "developer",
                "mode": "developer",
                "language": "python",
                "duration": 60,
                "wpm": 72.0,
                "raw_wpm": 76.0,
                "accuracy": 96.5,
                "consistency": 89.0,
                "symbol_accuracy": 92.0,
                "correct_chars": 360,
                "incorrect_chars": 12,
                "extra_chars": 0,
                "missed_chars": 0,
                "key_stats": [{"key": "(", "attempts": 10, "mistakes": 1, "avg_ms": 145.0}],
                "client_date": "2026-11-30",
                "client_test_id": f"merge-{uuid.uuid4().hex}",
            }
        ],
        "key_stats": [],
    }
    m1 = client.post("/api/auth/merge-guest", json=guest_payload)
    assert m1.status_code == 200
    assert m1.json()["merged_count"] == 1

    # Repeat merge does not duplicate
    m2 = client.post("/api/auth/merge-guest", json=guest_payload)
    assert m2.status_code == 200
    assert m2.json()["merged_count"] == 0

    # Progress, heatmap, and profile reflect merged test
    prog = client.get("/api/progress?granularity=daily").json()
    assert prog["total_tests"] == 1
    hm = client.get("/api/heatmap").json()
    assert any(k["key"] == "(" for k in hm["keys"])
    prof = client.get("/api/profile").json()
    assert prof["xp"] > 0
    unlocked_ids = {b["id"] for b in prof["badges"] if b["unlocked"]}
    assert "first_test" in unlocked_ids
    assert "dev_debut" in unlocked_ids

    # Logout & login again
    client.post("/auth/logout")
    assert client.get("/api/me").json()["authenticated"] is False

    csrf2 = client.get("/api/me").json()["csrf_token"]
    login_res = client.post(
        "/auth/login",
        json={"username": uname, "password": "password123", "csrf_token": csrf2},
    )
    assert login_res.status_code == 200
    assert login_res.json()["authenticated"] is True


def test_new_seo_routes(client: TestClient) -> None:
    for path in (
        "/developer-typing-test",
        "/python-typing-test",
        "/javascript-typing-test",
        "/cpp-typing-test",
        "/progress",
    ):
        res = client.get(path)
        assert res.status_code == 200
        assert "<h1" in res.text


def test_db_rate_limiter_and_password_reset(client: TestClient) -> None:
    import hashlib
    import secrets
    import uuid
    from datetime import datetime, timedelta, timezone
    from app.database import SessionLocal
    from app.models import PasswordResetToken, User
    from app.security import auth_rate_limiter

    db = SessionLocal()
    try:
        auth_rate_limiter.reset(db)
        me = client.get("/api/me").json()
        csrf = me["csrf_token"]
        uname = f"reset_{uuid.uuid4().hex[:8]}"

        res = client.post(
            "/auth/signup",
            json={"username": uname, "password": "oldPassword1", "csrf_token": csrf},
        )
        assert res.status_code == 201

        # Add recovery email
        csrf2 = client.get("/api/me").json()["csrf_token"]
        email_res = client.post(
            "/api/profile/email",
            json={"email": f"{uname}@example.com", "csrf_token": csrf2},
        )
        assert email_res.status_code == 200

        # Request forgot-password
        forgot_res = client.post(
            "/auth/forgot-password",
            json={"identifier": f"{uname}@example.com", "csrf_token": csrf2},
        )
        assert forgot_res.status_code == 200

        # Verify token row exists and test reset-password with a known token
        user = db.query(User).filter(User.username == uname).first()
        assert user is not None
        raw_tok = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hashlib.sha256(raw_tok.encode("utf-8")).hexdigest(),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
                used=0,
            )
        )
        db.commit()

        reset_res = client.post(
            "/auth/reset-password",
            json={"token": raw_tok, "new_password": "newPassword2", "csrf_token": csrf2},
        )
        assert reset_res.status_code == 200

        # Re-using the same token fails
        reuse_res = client.post(
            "/auth/reset-password",
            json={"token": raw_tok, "new_password": "anotherPassword3", "csrf_token": csrf2},
        )
        assert reuse_res.status_code == 400

        # Login with new password succeeds
        client.post("/auth/logout")
        csrf3 = client.get("/api/me").json()["csrf_token"]
        login_res = client.post(
            "/auth/login",
            json={"username": uname, "password": "newPassword2", "csrf_token": csrf3},
        )
        assert login_res.status_code == 200
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Feature 1 & 2 Tests: Verified Certificates & Survival Mode
# ---------------------------------------------------------------------------


def test_certificate_signing_and_verification() -> None:
    from app.certificates import (
        generate_verification_id,
        verify_verification_id_signature,
    )

    vid = generate_verification_id()
    assert vid.startswith("KV-")
    assert verify_verification_id_signature(vid) is True
    # Tampered signature or random ID fails
    assert verify_verification_id_signature(vid[:-1] + ("0" if vid[-1] != "0" else "1")) is False
    assert verify_verification_id_signature("KV-DEADBEEF-0000000000") is False


def test_certificate_access_rules_and_verify_page(client: TestClient) -> None:
    import uuid
    from app.database import SessionLocal
    from app.models import Certificate
    from app.security import auth_rate_limiter

    db = SessionLocal()
    try:
        auth_rate_limiter.reset(db)
        client.post("/auth/logout")

        # Guest cannot create a certificate
        guest_res = client.post("/api/certificates", json={"result_id": 1})
        assert guest_res.status_code == 401

        # User A signs up and records a 60s result
        me = client.get("/api/me").json()
        csrf = me["csrf_token"]
        user_a = f"certa_{uuid.uuid4().hex[:8]}"
        client.post(
            "/auth/signup",
            json={"username": user_a, "password": "password123", "csrf_token": csrf},
        )
        res_a = client.post(
            "/api/results",
            json={
                "level": "learner",
                "mode": "standard",
                "duration": 60,
                "wpm": 78.0,
                "raw_wpm": 81.0,
                "accuracy": 97.5,
                "consistency": 90.0,
                "correct_chars": 390,
                "incorrect_chars": 8,
                "extra_chars": 0,
                "missed_chars": 0,
                "client_test_id": f"c-{uuid.uuid4().hex}",
            },
        )
        assert res_a.status_code == 201
        result_id = res_a.json()["id"]

        # Create certificate (one per result)
        c1 = client.post("/api/certificates", json={"result_id": result_id})
        assert c1.status_code == 201
        vid = c1.json()["verification_id"]
        assert "cert_master" in c1.json()["new_badges"]

        c2 = client.post("/api/certificates", json={"result_id": result_id})
        assert c2.status_code == 201
        assert c2.json()["verification_id"] == vid

        # PNG download works
        img_res = client.get(f"/api/certificates/{vid}/image")
        assert img_res.status_code == 200
        assert img_res.headers["content-type"] == "image/png"
        assert img_res.content[:4] == b"\x89PNG"

        # Public verify page (valid, noindex, no email leaked)
        v_valid = client.get(f"/verify/{vid}")
        assert v_valid.status_code == 200
        assert "VERIFIED CERTIFICATE" in v_valid.text
        assert 'content="noindex, nofollow"' in v_valid.text
        assert user_a in v_valid.text

        # Invalid ID
        v_bad = client.get("/verify/KV-00000000-0000000000")
        assert v_bad.status_code == 200
        assert "Certificate not found or invalid" in v_bad.text

        # Revoked ID
        cert_row = db.query(Certificate).filter(Certificate.verification_id == vid).first()
        assert cert_row is not None
        cert_row.revoked = True
        db.commit()
        v_revoked = client.get(f"/verify/{vid}")
        assert v_revoked.status_code == 200
        assert "This certificate has been revoked" in v_revoked.text

        # User B cannot issue certificate for User A's result
        client.post("/auth/logout")
        csrf_b = client.get("/api/me").json()["csrf_token"]
        user_b = f"certb_{uuid.uuid4().hex[:8]}"
        client.post(
            "/auth/signup",
            json={"username": user_b, "password": "password123", "csrf_token": csrf_b},
        )
        forbidden = client.post("/api/certificates", json={"result_id": result_id})
        assert forbidden.status_code == 404
    finally:
        db.close()


def test_survival_validation_badges_and_guest_merge(client: TestClient) -> None:
    import uuid
    from app.database import SessionLocal
    from app.security import auth_rate_limiter

    db = SessionLocal()
    try:
        auth_rate_limiter.reset(db)

        # Reject impossible wave/score
        bad_wave = client.post(
            "/api/survival/scores",
            json={
                "level": "beginner",
                "score": 500,
                "wave": 50,
                "wpm": 60,
                "accuracy": 95,
                "words_destroyed": 6,
                "longest_combo": 4,
                "duration_seconds": 15,
            },
        )
        assert bad_wave.status_code == 422

        bad_score = client.post(
            "/api/survival/scores",
            json={
                "level": "beginner",
                "score": 999999,
                "wave": 2,
                "wpm": 60,
                "accuracy": 95,
                "words_destroyed": 10,
                "longest_combo": 5,
                "duration_seconds": 30,
            },
        )
        assert bad_score.status_code == 422

        # Signup and merge a Wave 10 guest survival score
        client.post("/auth/logout")
        csrf = client.get("/api/me").json()["csrf_token"]
        uname = f"surv_{uuid.uuid4().hex[:8]}"
        client.post(
            "/auth/signup",
            json={"username": uname, "password": "password123", "csrf_token": csrf},
        )

        score_id = f"s-{uuid.uuid4().hex}"
        merge_payload = {
            "results": [],
            "key_stats": [],
            "survival_scores": [
                {
                    "level": "learner",
                    "score": 3200,
                    "wave": 10,
                    "wpm": 68.0,
                    "accuracy": 94.0,
                    "words_destroyed": 45,
                    "longest_combo": 12,
                    "duration_seconds": 95,
                    "client_date": "2026-12-02",
                    "client_score_id": score_id,
                }
            ],
        }
        m1 = client.post("/api/auth/merge-guest", json=merge_payload)
        assert m1.status_code == 200
        assert m1.json()["merged_count"] == 1

        # High score and Survivor badge recorded
        best = client.get("/api/survival/best").json()
        assert best["bests"]["learner"]["score"] == 3200
        prof = client.get("/api/profile").json()
        unlocked = {b["id"] for b in prof["badges"] if b["unlocked"]}
        assert "survivor" in unlocked
    finally:
        db.close()


def test_short_durations_xp_cap_consistency_and_certificate_rule(client: TestClient) -> None:
    import uuid
    from app.calculations import calculate_consistency
    from app.database import SessionLocal
    from app.rpg import SHORT_TEST_DAILY_XP_CAP, calculate_xp_award
    from app.security import auth_rate_limiter

    # Short-test consistency edge cases (1 sample or 2 samples)
    assert calculate_consistency([65]) == 100.0
    assert 0.0 <= calculate_consistency([50, 70]) < 100.0

    # Proportional XP scaling across 15s < 30s < 45s < 60s
    xp15 = calculate_xp_award(80, 96, "beginner", 15, 100)
    xp30 = calculate_xp_award(80, 96, "beginner", 30, 200)
    xp45 = calculate_xp_award(80, 96, "beginner", 45, 300)
    xp60 = calculate_xp_award(80, 96, "beginner", 60, 400)
    assert 0 < xp15 < xp30 < xp45 < xp60

    db = SessionLocal()
    try:
        auth_rate_limiter.reset(db)
        client.post("/auth/logout")
        csrf = client.get("/api/me").json()["csrf_token"]
        uname = f"short_{uuid.uuid4().hex[:8]}"
        client.post(
            "/auth/signup",
            json={"username": uname, "password": "password123", "csrf_token": csrf},
        )

        # Submit multiple 15s tests and verify daily short-test XP cap holds
        total_short_xp = 0
        last_short_id = None
        for i in range(6):
            r = client.post(
                "/api/results",
                json={
                    "level": "master",
                    "mode": "standard",
                    "duration": 15,
                    "wpm": 140.0,
                    "raw_wpm": 145.0,
                    "accuracy": 99.0,
                    "consistency": 92.0,
                    "correct_chars": 175,
                    "incorrect_chars": 2,
                    "extra_chars": 0,
                    "missed_chars": 0,
                    "client_date": "2026-12-03",
                    "client_test_id": f"s15-{i}-{uuid.uuid4().hex}",
                },
            )
            assert r.status_code == 201
            total_short_xp += r.json()["xp_gained"]
            last_short_id = r.json()["id"]

        assert total_short_xp <= SHORT_TEST_DAILY_XP_CAP

        # Certificate rejected for < 60s tests
        cert_short = client.post("/api/certificates", json={"result_id": last_short_id})
        assert cert_short.status_code == 400
    finally:
        db.close()
