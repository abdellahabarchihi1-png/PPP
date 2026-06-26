"""
Tests Alert Service — SENTINEL v2
pytest services/alert/tests.py -v
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient


# ── Fixture client (Kafka mocké) ───────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with patch("main.AIOKafkaConsumer") as mock_consumer_cls:
        mock_consumer = AsyncMock()
        mock_consumer.start = AsyncMock()
        mock_consumer.stop = AsyncMock()
        # Consumer qui ne produit jamais de messages pendant les tests
        mock_consumer.__aiter__ = AsyncMock(return_value=iter([]))
        mock_consumer_cls.return_value = mock_consumer

        from main import app
        with TestClient(app) as c:
            yield c


# ── Health ─────────────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "channels" in data
    for channel in ("email", "sms", "push"):
        assert channel in data["channels"]


# ── Config ─────────────────────────────────────────────────────────────────────

def test_config_endpoint(client):
    r = client.get("/alerts/config")
    assert r.status_code == 200
    data = r.json()
    assert "channels" in data
    assert "thresholds" in data
    for channel in ("email", "sms", "push"):
        assert channel in data["channels"]
        assert "enabled" in data["channels"][channel]
        assert "min_score" in data["channels"][channel]


def test_config_thresholds_ordering(client):
    """Les seuils doivent être cohérents : email <= sms <= critical."""
    r = client.get("/alerts/config")
    t = r.json()["thresholds"]
    assert t["email"] <= t["sms"]
    assert t["sms"] <= t["critical"]


# ── Templates ─────────────────────────────────────────────────────────────────

def test_email_html_template():
    from main import build_email_html, AlertPayload
    import uuid
    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-TEST-001",
        fraud_score=0.92,
        risk_level="critical",
        amount=15000.0,
        source_account="ACC-001",
        destination_account="ACC-002",
        country="NG",
        shap_top_reason="Montant 400% vs moyenne",
        created_at="2026-01-01T03:00:00Z",
    )
    html = build_email_html(alert)
    assert "TX-TEST-001" in html
    assert "CRITICAL" in html
    assert "15" in html          # montant présent
    assert "NG" in html
    assert "Montant 400%" in html
    assert "<html" in html.lower()


def test_email_html_without_shap_reason():
    from main import build_email_html, AlertPayload
    import uuid
    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-NO-SHAP",
        fraud_score=0.75,
        risk_level="high",
        amount=5000.0,
        source_account="A1",
        destination_account="A2",
        country="FR",
        shap_top_reason=None,
        created_at="2026-01-01T10:00:00Z",
    )
    # Ne doit pas planter si shap_top_reason est None
    html = build_email_html(alert)
    assert "TX-NO-SHAP" in html


def test_sms_text_template():
    from main import build_sms_text, AlertPayload
    import uuid
    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-SMS-001",
        fraud_score=0.88,
        risk_level="high",
        amount=8500.0,
        source_account="S1",
        destination_account="D1",
        country="KP",
        created_at="2026-01-01T02:00:00Z",
    )
    sms = build_sms_text(alert)
    assert "SENTINEL" in sms
    assert "HIGH" in sms
    assert "KP" in sms
    assert len(sms) <= 320   # SMS standard max 2 segments


# ── AlertPayload validation ────────────────────────────────────────────────────

def test_alert_payload_valid():
    from main import AlertPayload
    import uuid
    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-001",
        fraud_score=0.95,
        risk_level="critical",
        amount=20000.0,
        source_account="ACC-SRC",
        destination_account="ACC-DST",
        country="IR",
        created_at="2026-01-01T03:00:00Z",
    )
    assert alert.fraud_score == 0.95
    assert alert.risk_level == "critical"
    assert alert.shap_top_reason is None   # optionnel → None par défaut


def test_alert_payload_all_risk_levels():
    from main import AlertPayload
    import uuid
    for level in ("low", "medium", "high", "critical"):
        alert = AlertPayload(
            alert_id=str(uuid.uuid4()),
            transaction_id=f"TX-{level}",
            fraud_score=0.5,
            risk_level=level,
            amount=1000.0,
            source_account="A",
            destination_account="B",
            country="FR",
            created_at="2026-01-01T00:00:00Z",
        )
        assert alert.risk_level == level


# ── Dispatch logic ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_no_channels_mock_mode():
    """Sans credentials, dispatch ne plante pas — mode mock."""
    from main import dispatch_alert, AlertPayload, settings
    import uuid

    # S'assurer que les canaux sont désactivés (pas de credentials en test)
    settings.email_enabled = False
    settings.sms_enabled = False
    settings.push_enabled = False

    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-DISPATCH-TEST",
        fraud_score=0.95,
        risk_level="critical",
        amount=50000.0,
        source_account="S",
        destination_account="D",
        country="NG",
        created_at="2026-01-01T03:00:00Z",
    )
    result = await dispatch_alert(alert)
    assert result.alert_id == alert.alert_id
    assert isinstance(result.channels_attempted, list)
    assert isinstance(result.channels_succeeded, list)
    assert isinstance(result.channels_failed, list)


@pytest.mark.asyncio
async def test_dispatch_email_channel_called():
    """Vérifie que send_email est appelé quand email_enabled=True et score >= seuil."""
    from main import dispatch_alert, AlertPayload, settings
    import uuid

    settings.email_enabled = True
    settings.email_min_score = 0.60

    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-EMAIL-TEST",
        fraud_score=0.85,
        risk_level="high",
        amount=12000.0,
        source_account="S",
        destination_account="D",
        country="FR",
        created_at="2026-01-01T10:00:00Z",
    )

    with patch("main.send_email", new_callable=AsyncMock, return_value=True) as mock_email:
        result = await dispatch_alert(alert)
        mock_email.assert_called_once()
        assert "email" in result.channels_succeeded

    # Remettre à False pour les autres tests
    settings.email_enabled = False


@pytest.mark.asyncio
async def test_dispatch_below_threshold_skips_sms():
    """Un score en dessous du seuil SMS ne doit pas envoyer de SMS."""
    from main import dispatch_alert, AlertPayload, settings
    import uuid

    settings.sms_enabled = True
    settings.sms_min_score = 0.75

    alert = AlertPayload(
        alert_id=str(uuid.uuid4()),
        transaction_id="TX-NO-SMS",
        fraud_score=0.65,    # en dessous du seuil SMS
        risk_level="medium",
        amount=3000.0,
        source_account="S",
        destination_account="D",
        country="FR",
        created_at="2026-01-01T14:00:00Z",
    )

    with patch("main.send_sms", new_callable=AsyncMock, return_value=True) as mock_sms:
        await dispatch_alert(alert)
        mock_sms.assert_not_called()   # SMS ne doit pas être appelé

    settings.sms_enabled = False


# ── /alerts/test endpoint ──────────────────────────────────────────────────────

def test_test_alert_endpoint_default(client):
    with patch("main.dispatch_alert", new_callable=AsyncMock) as mock_dispatch:
        from main import DispatchResult
        mock_dispatch.return_value = DispatchResult(
            alert_id="test-123",
            channels_attempted=[],
            channels_succeeded=[],
            channels_failed=[],
        )
        r = client.post("/alerts/test")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "sent"
        assert "result" in data


def test_test_alert_endpoint_custom_params(client):
    with patch("main.dispatch_alert", new_callable=AsyncMock) as mock_dispatch:
        from main import DispatchResult
        mock_dispatch.return_value = DispatchResult(
            alert_id="test-456",
            channels_attempted=["email"],
            channels_succeeded=["email"],
            channels_failed=[],
        )
        r = client.post("/alerts/test", params={"risk_level": "critical", "score": 0.97})
        assert r.status_code == 200