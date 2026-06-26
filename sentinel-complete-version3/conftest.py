"""
conftest.py — Configuration globale pytest pour SENTINEL
=========================================================
Placé à la racine du projet (sentinel-complete-version3/conftest.py),
ce fichier est chargé automatiquement avant tous les tests.
"""
import sys
import os
import pytest


# ── Paths ──────────────────────────────────────────────────────────────────────
# Ajoute chaque service au sys.path pour que les imports relatifs fonctionnent
# quand on lance pytest depuis la racine du projet.

BASE = os.path.dirname(__file__)

SERVICE_DIRS = [
    "services/ml",
    "services/auth",
    "services/transaction",
    "services/biometric",
    "services/alert",
    "services/graph",
]

for service in SERVICE_DIRS:
    path = os.path.join(BASE, service)
    if path not in sys.path:
        sys.path.insert(0, path)


# ── Markers ────────────────────────────────────────────────────────────────────

def pytest_configure(config):
    config.addinivalue_line("markers", "slow: test lent (entraînement ML, I/O réel)")
    config.addinivalue_line("markers", "integration: test nécessitant Docker/Kafka/Neo4j")
    config.addinivalue_line("markers", "unit: test unitaire sans dépendances externes")


# ── Fixtures partagées ─────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def ml_engine_tmp(tmp_path_factory):
    """
    Instance MLEngine avec modèles dans un dossier temporaire.
    Partagée sur toute la session de test (entraînement synthétique une seule fois).
    """
    import tempfile
    tmpdir = tmp_path_factory.mktemp("models")

    from unittest.mock import patch, MagicMock
    with patch("ml_engine.structlog.get_logger", return_value=MagicMock()):
        from ml_engine import MLEngine
        engine = MLEngine(model_path=str(tmpdir), shap_enabled=False)
    return engine


@pytest.fixture
def sample_low_risk_tx():
    """Transaction légère, faible risque."""
    return {
        "transaction_id": "LOW-RISK-001",
        "amount": 42.50,
        "hour": 14,
        "country": "FR",
        "source": "FR_ACC_001",
        "dest": "FR_ACC_002",
        "merchant_cat": "food",
        "biometric_score": 0.92,
    }


@pytest.fixture
def sample_high_risk_tx():
    """Transaction à très haut risque — tous les signaux allumés."""
    return {
        "transaction_id": "HIGH-RISK-001",
        "amount": 85_000.0,
        "hour": 3,
        "country": "KP",          # Corée du Nord
        "source": "MULE_ACC",
        "dest": "MULE_ACC",       # même compte source/dest
        "merchant_cat": "crypto",
        "biometric_score": 0.02,  # bot
    }


@pytest.fixture
def valid_transaction_payload():
    """Payload HTTP valide pour le Transaction Service."""
    return {
        "account_from": "FR7630006000011234567890189",
        "account_to":   "FR7630004000031234567890143",
        "amount":       250.00,
        "currency":     "EUR",
        "transaction_type": "transfer",
        "channel":      "web",
        "country":      "FR",
        "ip_address":   "192.168.1.100",
    }