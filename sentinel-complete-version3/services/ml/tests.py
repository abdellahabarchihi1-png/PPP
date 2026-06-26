"""
Tests ML Service — pytest
"""
import pytest
import numpy as np
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient


# ── ML Engine tests ───────────────────────────────────────────────────────────

def test_feature_engineering():
    from ml_engine import MLEngine
    engine = MLEngine.__new__(MLEngine)
    engine.model_path = MagicMock()

    X = engine._build_features(
        amount=10000.0, hour=3, country="NG",
        source="ACC001", dest="ACC002",
        merchant_cat="crypto", biometric_score=0.2
    )
    assert X.shape == (1, 10)
    assert X[0, 4] == 1.0   # is_international (NG not in base list)
    assert X[0, 5] == 0.0   # is_same_account
    assert X[0, 6] == 1.0   # is_night (hour=3)
    assert X[0, 7] == 1.0   # is_high_risk_country (NG)


def test_same_account_flag():
    from ml_engine import MLEngine
    engine = MLEngine.__new__(MLEngine)
    engine.model_path = MagicMock()

    X = engine._build_features(
        amount=500.0, hour=10, country="FR",
        source="SAME", dest="SAME",
        merchant_cat="retail", biometric_score=0.9
    )
    assert X[0, 5] == 1.0   # is_same_account


def test_risk_levels():
    from ml_engine import MLEngine
    engine = MLEngine.__new__(MLEngine)

    assert engine._score_to_risk(0.95) == "critical"
    assert engine._score_to_risk(0.80) == "high"
    assert engine._score_to_risk(0.50) == "medium"
    assert engine._score_to_risk(0.20) == "low"


def test_synthetic_data_shape():
    from ml_engine import MLEngine
    X, y = MLEngine._generate_synthetic_data(n_samples=200)
    assert X.shape == (200, 10)
    assert y.shape == (200,)
    assert set(np.unique(y)) == {0, 1}


def test_predict_output_keys():
    """Test que predict() retourne les bonnes clés."""
    from ml_engine import MLEngine
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = MLEngine(model_path=tmpdir, shap_enabled=False)
        result = engine.predict(
            transaction_id="test-001",
            amount=5000.0, hour=14, country="US",
            source="A1", dest="B2",
            merchant_cat="electronics", biometric_score=0.7
        )
        assert "transaction_id" in result
        assert "fraud_score" in result
        assert "risk_level" in result
        assert "model_used" in result
        assert 0.0 <= result["fraud_score"] <= 1.0
        assert result["risk_level"] in ("low", "medium", "high", "critical")


def test_high_risk_transaction():
    """Une transaction à très haut risque doit scorer > 0.5."""
    from ml_engine import MLEngine
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = MLEngine(model_path=tmpdir, shap_enabled=False)
        result = engine.predict(
            transaction_id="high-risk-001",
            amount=100000.0, hour=3, country="KP",  # Corée du Nord, 3h du matin
            source="ACC_X", dest="ACC_X",  # même compte
            merchant_cat="crypto", biometric_score=0.05  # bot
        )
        assert result["fraud_score"] > 0.5, f"Expected high score, got {result['fraud_score']}"


def test_low_risk_transaction():
    """Une transaction normale doit scorer < 0.5."""
    from ml_engine import MLEngine
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = MLEngine(model_path=tmpdir, shap_enabled=False)
        result = engine.predict(
            transaction_id="low-risk-001",
            amount=45.0, hour=14, country="FR",
            source="ACC_A", dest="ACC_B",
            merchant_cat="food", biometric_score=0.95
        )
        assert result["fraud_score"] < 0.5, f"Expected low score, got {result['fraud_score']}"


# ── API tests ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        with patch("config.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                service_port=8004,
                model_path=tmpdir,
                shap_enabled=False,
                database_url="",
                kafka_bootstrap_servers="",
                kafka_topic_transactions="transactions",
                kafka_group_id="test-group",
                retrain_min_samples=100,
            )
            from main import app
            with TestClient(app) as c:
                yield c


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["model_loaded"] is True


def test_predict_endpoint(client):
    payload = {
        "transaction_id": "api-test-001",
        "amount": 250.0,
        "source_account": "FR001",
        "destination_account": "FR002",
        "country": "FR",
        "hour_utc": 10,
        "is_international": False,
        "merchant_category": "retail",
        "biometric_score": 0.9,
    }
    r = client.post("/predict", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["transaction_id"] == "api-test-001"
    assert 0.0 <= data["fraud_score"] <= 1.0


def test_model_info_endpoint(client):
    r = client.get("/model/info")
    assert r.status_code == 200
    data = r.json()
    assert "version" in data
    assert "features" in data
    assert len(data["features"]) == 10
