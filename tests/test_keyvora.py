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
    res = client.post("/api/results", json=valid_payload)
    assert res.status_code == 201
    assert res.json()["duration"] == 60

    # Reject > 300 seconds
    for bad_duration in (301, 360, 600, 45):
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
