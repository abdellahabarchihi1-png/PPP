"""
Tests Auth Service — SENTINEL v2
pytest services/auth/tests.py -v
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch


# ── Fixture client ─────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    from main import app
    with TestClient(app) as c:
        yield c


# ── Helpers ────────────────────────────────────────────────────────────────────

def get_token(client, username="admin", password="Admin@Sentinel2026!"):
    """Récupère un JWT valide pour les tests nécessitant une auth."""
    r = client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    assert r.status_code == 200, f"Login failed: {r.text}"
    return r.json()["access_token"]


# ── Health ─────────────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert data["service"] == "auth"
    assert "users_count" in data


def test_root(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["service"] == "Sentinel Auth & KYC Service"


# ── Login ──────────────────────────────────────────────────────────────────────

def test_login_admin_success(client):
    r = client.post(
        "/auth/login",
        data={"username": "admin", "password": "Admin@Sentinel2026!"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert len(data["access_token"]) > 20


def test_login_analyst_success(client):
    r = client.post(
        "/auth/login",
        data={"username": "analyst", "password": "Analyst@2026!"},
    )
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    r = client.post(
        "/auth/login",
        data={"username": "admin", "password": "wrongpassword"},
    )
    assert r.status_code == 401
    assert "Identifiants incorrects" in r.json()["detail"]


def test_login_unknown_user(client):
    r = client.post(
        "/auth/login",
        data={"username": "hacker", "password": "password123"},
    )
    assert r.status_code == 401


def test_login_empty_credentials(client):
    r = client.post(
        "/auth/login",
        data={"username": "", "password": ""},
    )
    assert r.status_code in (401, 422)


# ── /auth/me ───────────────────────────────────────────────────────────────────

def test_me_authenticated(client):
    token = get_token(client)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["username"] == "admin"
    assert data["email"] == "admin@sentinel.io"
    assert data["kyc_verified"] is True


def test_me_unauthenticated(client):
    r = client.get("/auth/me")
    assert r.status_code == 401


def test_me_invalid_token(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert r.status_code == 401


def test_me_analyst(client):
    token = get_token(client, username="analyst", password="Analyst@2026!")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["username"] == "analyst"


# ── Register ───────────────────────────────────────────────────────────────────

def test_register_new_user(client):
    r = client.post(
        "/auth/register",
        params={"username": "testuser", "email": "test@sentinel.io", "password": "Test@2026!"},
    )
    assert r.status_code == 200
    assert r.json()["username"] == "testuser"


def test_register_duplicate_user(client):
    # Premier enregistrement
    client.post(
        "/auth/register",
        params={"username": "dupuser", "email": "dup@sentinel.io", "password": "Dup@2026!"},
    )
    # Deuxième enregistrement avec le même username
    r = client.post(
        "/auth/register",
        params={"username": "dupuser", "email": "dup2@sentinel.io", "password": "Dup2@2026!"},
    )
    assert r.status_code == 400
    assert "déjà existant" in r.json()["detail"]


def test_registered_user_can_login(client):
    client.post(
        "/auth/register",
        params={"username": "newanalyst", "email": "new@sentinel.io", "password": "New@2026!"},
    )
    r = client.post(
        "/auth/login",
        data={"username": "newanalyst", "password": "New@2026!"},
    )
    assert r.status_code == 200
    assert "access_token" in r.json()


# ── KYC ────────────────────────────────────────────────────────────────────────

def test_kyc_verify_authenticated(client):
    token = get_token(client)
    r = client.post(
        "/kyc/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={"document_id": "FR123456789", "document_type": "passport"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "verified"
    assert data["user"] == "admin"
    assert "kyc_data" in data
    assert data["kyc_data"]["verified"] is True
    assert 0.0 <= data["kyc_data"]["confidence_score"] <= 1.0


def test_kyc_verify_unauthenticated(client):
    r = client.post(
        "/kyc/verify",
        json={"document_id": "FR123456789", "document_type": "passport"},
    )
    assert r.status_code == 401


def test_kyc_all_document_types(client):
    token = get_token(client)
    for doc_type in ("passport", "id_card", "driver_license"):
        r = client.post(
            "/kyc/verify",
            headers={"Authorization": f"Bearer {token}"},
            json={"document_id": "DOC001", "document_type": doc_type},
        )
        assert r.status_code == 200, f"Failed for doc_type={doc_type}"


# ── JWT Security ───────────────────────────────────────────────────────────────

def test_jwt_token_structure(client):
    """Vérifie que le JWT contient bien 3 parties (header.payload.signature)."""
    token = get_token(client)
    parts = token.split(".")
    assert len(parts) == 3, "JWT doit avoir 3 parties séparées par des points"


def test_two_logins_give_different_tokens(client):
    """Deux connexions consécutives donnent des tokens différents (timestamps différents)."""
    token1 = get_token(client)
    import time; time.sleep(1)
    token2 = get_token(client)
    assert token1 != token2