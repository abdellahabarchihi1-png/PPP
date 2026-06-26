"""
SENTINEL — Simulateur de transactions en temps réel
====================================================
Génère un flux continu de transactions (légitimes + frauduleuses)
et les envoie à l'API Transaction Service.

Usage :
    pip install httpx rich
    python simulate_transactions.py

    # Options :
    python simulate_transactions.py --url http://localhost:8002 --rate 2 --fraud-rate 0.15
"""

import argparse
import asyncio
import random
import uuid
from datetime import datetime, timezone

import numpy as np
import httpx

try:
    from rich.console import Console
    from rich.table import Table
    from rich.live import Live
    from rich import print as rprint
    RICH = True
except ImportError:
    RICH = False

console = Console() if RICH else None


# ── Configuration ──────────────────────────────────────────────────────────────

BASE_URL       = "http://localhost:8002"
LOGIN_URL      = "http://localhost:8001/auth/login"
DEFAULT_RATE   = 1      # transactions par seconde
DEFAULT_FRAUD  = 0.10   # 10% de transactions frauduleuses

# Comptes simulés
ACCOUNTS_LEGIT = [f"FR{i:020d}" for i in range(1000, 1050)]
ACCOUNTS_MULE  = [f"NG{i:020d}" for i in range(9000, 9010)]  # comptes mules

COUNTRIES_LEGIT = ["FR", "MA", "DZ", "TN", "BE", "CH", "DE", "ES"]
COUNTRIES_RISKY = ["NG", "KP", "IR", "SY", "VE", "MM"]

CHANNELS    = ["web", "mobile", "atm", "branch"]
CURRENCIES  = ["EUR", "USD", "MAD"]

TX_TYPES = ["transfer", "payment", "withdrawal", "deposit"]

# IPs simulées
IPS_LEGIT = [f"192.168.{random.randint(1,254)}.{random.randint(1,254)}" for _ in range(20)]
IPS_RISKY = [f"185.{random.randint(1,254)}.{random.randint(1,254)}.{random.randint(1,254)}" for _ in range(5)]


# ── Générateurs de transactions ────────────────────────────────────────────────

def make_legit_transaction() -> dict:
    """Transaction normale — faible risque."""
    amount = round(float(np.random.lognormal(mean=4.5, sigma=1.0)), 2)  # ~90€ moyen
    amount = max(1.0, min(amount, 5000.0))

    src = random.choice(ACCOUNTS_LEGIT)
    dst = random.choice([a for a in ACCOUNTS_LEGIT if a != src])

    return {
        "external_id":      str(uuid.uuid4()),
        "account_from":     src,
        "account_to":       dst,
        "amount":           amount,
        "currency":         random.choice(CURRENCIES),
        "transaction_type": random.choice(TX_TYPES),
        "ip_address":       random.choice(IPS_LEGIT),
        "country":          random.choice(COUNTRIES_LEGIT),
        "channel":          random.choice(CHANNELS),
        "metadata": {
            "device_fingerprint": str(uuid.uuid4())[:16],
            "session_duration":   random.randint(60, 1800),
            "biometric_score":    round(random.uniform(0.7, 1.0), 3),
        },
    }


def make_fraud_transaction(fraud_type: str = None) -> dict:
    """Transaction frauduleuse — signaux de risque activés."""
    fraud_type = fraud_type or random.choice([
        "high_amount", "risky_country", "same_account",
        "night_crypto", "mule_transfer"
    ])

    tx = make_legit_transaction()

    if fraud_type == "high_amount":
        tx["amount"] = round(random.uniform(15_000, 95_000), 2)
        tx["transaction_type"] = "wire_transfer"

    elif fraud_type == "risky_country":
        tx["country"] = random.choice(COUNTRIES_RISKY)
        tx["ip_address"] = random.choice(IPS_RISKY)
        tx["amount"] = round(random.uniform(5_000, 50_000), 2)

    elif fraud_type == "same_account":
        # Virement vers soi-même (structuration)
        tx["account_to"] = tx["account_from"]
        tx["amount"] = round(random.uniform(4_900, 9_900), 2)

    elif fraud_type == "night_crypto":
        tx["transaction_type"] = "crypto"
        tx["amount"] = round(random.uniform(2_000, 30_000), 2)
        tx["metadata"]["biometric_score"] = round(random.uniform(0.0, 0.2), 3)

    elif fraud_type == "mule_transfer":
        tx["account_to"] = random.choice(ACCOUNTS_MULE)
        tx["country"] = random.choice(COUNTRIES_RISKY)
        tx["amount"] = round(random.uniform(500, 9_999), 2)
        tx["metadata"]["biometric_score"] = round(random.uniform(0.0, 0.3), 3)

    return tx, fraud_type


# ── Authentification ───────────────────────────────────────────────────────────

async def get_token(client: httpx.AsyncClient) -> str | None:
    """Récupère un JWT depuis le service auth."""
    try:
        r = await client.post(
            LOGIN_URL,
            data={"username": "admin", "password": "Admin@Sentinel2026!"},
        )
        if r.status_code == 200:
            return r.json().get("access_token")
    except Exception as e:
        print(f"[Auth] Erreur : {e}")
    return None


# ── Envoi ──────────────────────────────────────────────────────────────────────

async def send_transaction(client: httpx.AsyncClient, payload: dict, token: str) -> dict | None:
    """Envoie une transaction au Transaction Service et retourne la réponse."""
    try:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        r = await client.post(
            f"{BASE_URL}/transactions",
            json=payload,
            headers=headers,
            timeout=10.0,
        )
        if r.status_code in (200, 201):
            return r.json()
        else:
            print(f"[API] Erreur {r.status_code}: {r.text[:100]}")
    except httpx.ConnectError:
        print(f"[API] ❌ Impossible de joindre {BASE_URL} — l'app est-elle démarrée ?")
    except Exception as e:
        print(f"[API] Erreur inattendue : {e}")
    return None


# ── Stats en temps réel ────────────────────────────────────────────────────────

class Stats:
    def __init__(self):
        self.total     = 0
        self.fraud     = 0
        self.legit     = 0
        self.errors    = 0
        self.critical  = 0
        self.high      = 0
        self.scores    = []
        self.start     = datetime.now()

    def add(self, response: dict | None, is_fraud_sent: bool):
        if response is None:
            self.errors += 1
            return
        self.total += 1
        score = response.get("fraud_score", 0) or 0
        risk  = response.get("risk_level", "low") or "low"
        self.scores.append(score)
        if is_fraud_sent:
            self.fraud += 1
        else:
            self.legit += 1
        if risk == "critical":
            self.critical += 1
        elif risk == "high":
            self.high += 1

    def avg_score(self):
        return sum(self.scores) / len(self.scores) if self.scores else 0

    def elapsed(self):
        return (datetime.now() - self.start).seconds


# ── Boucle principale ──────────────────────────────────────────────────────────

async def run(url: str, rate: float, fraud_rate: float, max_tx: int):
    global BASE_URL
    BASE_URL = url

    stats = Stats()
    interval = 1.0 / rate

    print(f"\n🛡️  SENTINEL — Simulateur de transactions")
    print(f"   URL      : {url}")
    print(f"   Débit    : {rate} tx/s")
    print(f"   Fraude   : {fraud_rate*100:.0f}%")
    print(f"   Max      : {'∞' if max_tx == 0 else max_tx} transactions")
    print(f"   Démarrage...\n")

    async with httpx.AsyncClient() as client:
        token = await get_token(client)
        if token:
            print("✅ Authentifié avec succès")
        else:
            print("⚠️  Pas de token — envoi sans auth")

        tx_count = 0
        while max_tx == 0 or tx_count < max_tx:
            is_fraud = random.random() < fraud_rate
            fraud_type = None

            if is_fraud:
                payload, fraud_type = make_fraud_transaction()
            else:
                payload = make_legit_transaction()

            response = await send_transaction(client, payload, token)
            stats.add(response, is_fraud)
            tx_count += 1

            # Affichage console
            if response:
                score     = response.get("fraud_score", 0) or 0
                risk      = response.get("risk_level", "?") or "?"
                amount    = payload["amount"]
                country   = payload.get("country", "??")
                icon = "🚨" if risk == "critical" else "⚠️" if risk == "high" else "✅"

                tag = f"[{fraud_type}]" if fraud_type else "[legit]"
                print(
                    f"{icon} #{tx_count:04d} | {amount:>10.2f}€ | "
                    f"{country} | score={score:.3f} | {risk:<8} | {tag}"
                )
            else:
                print(f"❌ #{tx_count:04d} | Erreur d'envoi")

            # Résumé toutes les 20 transactions
            if tx_count % 20 == 0:
                print(f"\n--- Résumé après {tx_count} tx ---")
                print(f"  Légitimes : {stats.legit}  |  Fraudes : {stats.fraud}")
                print(f"  Critiques : {stats.critical}  |  High : {stats.high}")
                print(f"  Score moyen : {stats.avg_score():.3f}")
                print(f"  Erreurs : {stats.errors}")
                print(f"  Durée : {stats.elapsed()}s\n")

            await asyncio.sleep(interval)

    print(f"\n✅ Simulation terminée — {stats.total} transactions envoyées")


# ── Point d'entrée ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sentinel — Simulateur de transactions")
    parser.add_argument("--url",        default="http://localhost:8002", help="URL Transaction Service")
    parser.add_argument("--rate",       type=float, default=DEFAULT_RATE,  help="Transactions par seconde")
    parser.add_argument("--fraud-rate", type=float, default=DEFAULT_FRAUD, help="Taux de fraude (0.0 à 1.0)")
    parser.add_argument("--max",        type=int,   default=0,             help="Nombre max de tx (0=infini)")
    args = parser.parse_args()

    asyncio.run(run(
        url=args.url,
        rate=args.rate,
        fraud_rate=args.fraud_rate,
        max_tx=args.max,
    ))