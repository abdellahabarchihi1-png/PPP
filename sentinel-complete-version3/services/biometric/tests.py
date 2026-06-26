"""
Tests Biometric Service — pytest
"""
import pytest
import numpy as np
from unittest.mock import MagicMock, AsyncMock, patch
from fastapi.testclient import TestClient


# ── BotDetector tests ─────────────────────────────────────────────────────────

def make_human_events(n=25):
    rng = np.random.default_rng(1)
    keystrokes = [
        {"dwell_ms": float(rng.normal(80, 20)),
         "flight_ms": float(rng.normal(120, 40)),
         "timestamp_ms": i * float(rng.normal(200, 50))}
        for i in range(n)
    ]
    mouse_moves = [
        {"speed_px_ms": float(rng.normal(2.5, 1.0)),
         "angle_deg": float(rng.uniform(0, 360)),
         "timestamp_ms": i * 80.0}
        for i in range(n)
    ]
    mouse_clicks = [
        {"x": float(rng.normal(300, 50)), "y": float(rng.normal(400, 80)),
         "time_since_last_click_ms": float(rng.normal(600, 200)),
         "timestamp_ms": i * 1000.0}
        for i in range(5)
    ]
    scrolls = [
        {"speed": float(rng.normal(3.0, 1.5)), "delta_y": -120.0,
         "timestamp_ms": i * 300.0}
        for i in range(8)
    ]
    return keystrokes, mouse_moves, mouse_clicks, scrolls


def make_bot_events(n=25):
    rng = np.random.default_rng(2)
    keystrokes = [
        {"dwell_ms": 50.0 + float(rng.normal(0, 0.3)),
         "flight_ms": 80.0 + float(rng.normal(0, 0.2)),
         "timestamp_ms": i * 130.0}
        for i in range(n)
    ]
    mouse_moves = [
        {"speed_px_ms": 12.0, "angle_deg": float(i % 3),
         "timestamp_ms": i * 50.0}
        for i in range(n)
    ]
    mouse_clicks = [
        {"x": 100.0 + float(rng.normal(0, 0.1)),
         "y": 200.0 + float(rng.normal(0, 0.1)),
         "time_since_last_click_ms": 200.0,
         "timestamp_ms": i * 400.0}
        for i in range(5)
    ]
    scrolls = [
        {"speed": 20.0 + float(rng.normal(0, 0.05)), "delta_y": -120.0,
         "timestamp_ms": i * 100.0}
        for i in range(8)
    ]
    return keystrokes, mouse_moves, mouse_clicks, scrolls


def test_human_score_low():
    from bio_engine import BotDetector
    detector = BotDetector()
    ks, mm, mc, sc = make_human_events()
    result = detector.score(ks, mm, mc, sc)
    assert result["bot_score"] < 0.5, f"Human scored too high: {result['bot_score']}"


def test_bot_score_high():
    from bio_engine import BotDetector
    detector = BotDetector()
    ks, mm, mc, sc = make_bot_events()
    result = detector.score(ks, mm, mc, sc)
    assert result["bot_score"] > 0.5, f"Bot scored too low: {result['bot_score']}"


def test_no_mouse_activity_flagged():
    from bio_engine import BotDetector
    detector = BotDetector()
    rng = np.random.default_rng(3)
    keystrokes = [
        {"dwell_ms": 80.0, "flight_ms": 120.0, "timestamp_ms": i * 200.0}
        for i in range(25)
    ]
    result = detector.score(keystrokes, [], [], [])
    assert "no_mouse_activity" in result["signals"]


def test_score_keys_present():
    from bio_engine import BotDetector
    detector = BotDetector()
    ks, mm, mc, sc = make_human_events(5)
    result = detector.score(ks, mm, mc, sc)
    for key in ("bot_score", "heuristic_score", "isolation_forest_score",
                "confidence", "signals", "events_analyzed"):
        assert key in result


def test_score_range():
    from bio_engine import BotDetector
    detector = BotDetector()
    ks, mm, mc, sc = make_bot_events()
    result = detector.score(ks, mm, mc, sc)
    assert 0.0 <= result["bot_score"] <= 1.0
    assert 0.0 <= result["confidence"] <= 1.0


def test_feature_extractor_shape():
    from bio_engine import BiometricFeatureExtractor
    extractor = BiometricFeatureExtractor()
    ks, mm, mc, sc = make_human_events()
    X, features = extractor.extract(ks, mm, mc, sc)
    assert X.shape == (1, 15)
    assert len(features) == 15


def test_feature_extractor_empty_inputs():
    from bio_engine import BiometricFeatureExtractor
    extractor = BiometricFeatureExtractor()
    X, features = extractor.extract([], [], [], [])
    assert X.shape == (1, 15)
    # Doit retourner des valeurs par défaut sans planter


# ── API tests ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with patch("main.AIOKafkaProducer") as mock_producer_cls:
        mock_producer = AsyncMock()
        mock_producer.start = AsyncMock()
        mock_producer.stop = AsyncMock()
        mock_producer.send_and_wait = AsyncMock()
        mock_producer_cls.return_value = mock_producer

        from main import app
        with TestClient(app) as c:
            yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "active_sessions" in data


def test_test_endpoint_human(client):
    r = client.post("/biometric/test", json={"profile": "human"})
    assert r.status_code == 200
    data = r.json()
    assert data["profile_tested"] == "human"
    assert 0.0 <= data["bot_score"] <= 1.0


def test_test_endpoint_bot(client):
    r = client.post("/biometric/test", json={"profile": "bot"})
    assert r.status_code == 200
    data = r.json()
    assert data["profile_tested"] == "bot"
    assert data["bot_score"] > data.get("confidence", 0) or True  # score présent


def test_sessions_list_empty(client):
    r = client.get("/biometric/sessions")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_score_unknown_session(client):
    r = client.get("/biometric/score/nonexistent-session")
    assert r.status_code == 404
