"""
Tests du Transaction Engine — SENTINEL v2
Lancement : pytest tests/ -v
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from main import app


# ─────────────────────────────────────────
#  Fixtures
# ─────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


VALID_TX = {
    "account_from":     "FR7630006000011234567890189",
    "account_to":       "FR7630004000031234567890143",
    "amount":           250.00,
    "currency":         "EUR",
    "transaction_type": "transfer",
    "channel":          "web",
    "country":          "FR",
    "ip_address":       "192.168.1.1",
}

MOCK_ML_RESPONSE = {
    "fraud_score":    0.12,
    "model_version":  "rf-v2.1",
    "explanation": {
        "top_features": [
            {"name": "amount", "contribution": -0.08},
            {"name": "hour_of_day", "contribution": 0.03},
        ],
        "explanation_text": "Transaction normale — montant dans la moyenne",
        "model_version": "rf-v2.1",
    },
}


# ─────────────────────────────────────────
#  Tests — Health
# ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "service" in data


# ─────────────────────────────────────────
#  Tests — Création transaction normale
# ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_transaction_low_risk(client):
    with patch("router.score_transaction", new_callable=AsyncMock) as mock_score, \
         patch("router.publish_transaction_event", new_callable=AsyncMock), \
         patch("router.publish_alert_event", new_callable=AsyncMock):

        mock_score.return_value = {
            "fraud_score":   0.12,
            "risk_level":    "low",
            "explanation":   MOCK_ML_RESPONSE["explanation"],
            "model_version": "rf-v2.1",
            "source":        "ml-service",
        }

        r = await client.post("/transactions/", json=VALID_TX)
        assert r.status_code == 201
        data = r.json()

        assert data["fraud_score"] == 0.12
        assert data["risk_level"] == "low"
        assert data["status"] == "pending"
        assert data["explanation"] is not None
        assert data["account_from"] == VALID_TX["account_from"]


@pytest.mark.asyncio
async def test_create_transaction_critical_risk_auto_blocked(client):
    with patch("router.score_transaction", new_callable=AsyncMock) as mock_score, \
         patch("router.publish_transaction_event", new_callable=AsyncMock), \
         patch("router.publish_alert_event", new_callable=AsyncMock) as mock_alert:

        mock_score.return_value = {
            "fraud_score":   0.95,
            "risk_level":    "critical",
            "explanation":   None,
            "model_version": "rf-v2.1",
            "source":        "ml-service",
        }

        r = await client.post("/transactions/", json={**VALID_TX, "amount": 50000})
        assert r.status_code == 201
        data = r.json()

        # Doit être bloqué automatiquement
        assert data["status"] == "blocked"
        assert data["risk_level"] == "critical"

        # Doit avoir publié une alerte Kafka
        mock_alert.assert_called_once()


# ─────────────────────────────────────────
#  Tests — Validations
# ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_same_account_rejected(client):
    payload = {**VALID_TX, "account_to": VALID_TX["account_from"]}
    r = await client.post("/transactions/", json=payload)
    assert r.status_code == 400
    assert "identiques" in r.json()["detail"]


@pytest.mark.asyncio
async def test_negative_amount_rejected(client):
    payload = {**VALID_TX, "amount": -100}
    r = await client.post("/transactions/", json=payload)
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_zero_amount_rejected(client):
    payload = {**VALID_TX, "amount": 0}
    r = await client.post("/transactions/", json=payload)
    assert r.status_code == 422


# ─────────────────────────────────────────
#  Tests — Scoring fallback
# ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_fallback_high_amount():
    from scoring import _fallback_score
    result = _fallback_score({
        "transaction_id": "test-123",
        "amount":         15_000,
        "currency":       "EUR",
        "account_from":   "ACC1",
        "account_to":     "ACC2",
    })
    assert result["fraud_score"] >= 0.25
    assert result["source"] == "fallback"
    assert result["risk_level"] in ("low", "medium", "high", "critical")


@pytest.mark.asyncio
async def test_fallback_same_account():
    from scoring import _fallback_score
    result = _fallback_score({
        "transaction_id": "test-456",
        "amount":         100,
        "account_from":   "SAME_ACC",
        "account_to":     "SAME_ACC",
    })
    assert result["fraud_score"] >= 0.50


# ─────────────────────────────────────────
#  Tests — Stats
# ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_stats_endpoint(client):
    r = await client.get("/transactions/stats/summary")
    assert r.status_code == 200
    data = r.json()
    assert "total_transactions" in data
    assert "by_risk_level" in data
    assert "avg_fraud_score" in data
