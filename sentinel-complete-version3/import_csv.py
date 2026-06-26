"""
SENTINEL — Import de transactions depuis un fichier CSV
=======================================================
Lit un CSV de transactions et les envoie au Transaction Service.

Format CSV attendu (colonnes obligatoires) :
    account_from, account_to, amount, country

Colonnes optionnelles :
    currency, transaction_type, ip_address, channel, external_id

Exemple de CSV minimal :
    account_from,account_to,amount,country
    FR001,FR002,250.00,FR
    FR003,NG001,15000.00,NG

Usage :
    pip install httpx pandas rich
    python import_csv.py --file mes_transactions.csv

    # Avec options :
    python import_csv.py --file data.csv --url http://localhost:8002 --batch 10 --delay 0.1

    # Générer un CSV d'exemple :
    python import_csv.py --generate-sample
"""

import argparse
import asyncio
import csv
import uuid
from pathlib import Path

import httpx

try:
    import pandas as pd
    PANDAS = True
except ImportError:
    PANDAS = False


# ── Configuration ──────────────────────────────────────────────────────────────

BASE_URL  = "http://localhost:8002"
LOGIN_URL = "http://localhost:8001/auth/login"

REQUIRED_COLUMNS = {"account_from", "account_to", "amount"}
OPTIONAL_COLUMNS = {
    "currency":         "EUR",
    "transaction_type": "transfer",
    "ip_address":       None,
    "channel":          "web",
    "country":          "FR",
    "external_id":      None,
}


# ── Génération d'un CSV d'exemple ─────────────────────────────────────────────

SAMPLE_CSV = """external_id,account_from,account_to,amount,currency,transaction_type,country,channel,ip_address
,FR7630006000011234567890001,FR7630006000011234567890002,125.50,EUR,payment,FR,web,192.168.1.10
,FR7630006000011234567890003,FR7630006000011234567890004,4200.00,EUR,transfer,FR,mobile,192.168.1.11
,FR7630006000011234567890005,FR7630006000011234567890006,89.99,EUR,payment,MA,web,10.0.0.5
,FR7630006000011234567890007,NG0000000000000000000000001,15000.00,USD,wire_transfer,NG,web,185.1.2.3
,FR7630006000011234567890008,FR7630006000011234567890008,4999.00,EUR,transfer,FR,web,192.168.1.20
,FR7630006000011234567890009,KP0000000000000000000000001,55000.00,USD,wire_transfer,KP,web,45.33.12.8
,FR7630006000011234567890010,FR7630006000011234567890011,32.00,EUR,payment,BE,mobile,10.1.1.1
,FR7630006000011234567890012,FR7630006000011234567890013,750.00,EUR,transfer,DE,web,192.168.5.20
,FR7630006000011234567890014,FR7630006000011234567890015,22000.00,EUR,transfer,SY,web,185.99.1.1
,FR7630006000011234567890016,FR7630006000011234567890017,18.50,MAD,payment,MA,mobile,10.2.3.4
"""

def generate_sample_csv(output_path: str = "sample_transactions.csv"):
    Path(output_path).write_text(SAMPLE_CSV.strip())
    print(f"✅ Fichier d'exemple généré : {output_path}")
    print("   Modifie-le puis lance :")
    print(f"   python import_csv.py --file {output_path}")


# ── Lecture CSV ────────────────────────────────────────────────────────────────

def read_csv(file_path: str) -> list[dict]:
    """Lit le CSV et retourne une liste de dicts normalisés."""
    rows = []
    path = Path(file_path)

    if not path.exists():
        print(f"❌ Fichier introuvable : {file_path}")
        return []

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        headers = set(reader.fieldnames or [])

        # Vérifier les colonnes obligatoires
        missing = REQUIRED_COLUMNS - headers
        if missing:
            print(f"❌ Colonnes manquantes dans le CSV : {missing}")
            print(f"   Colonnes trouvées : {headers}")
            return []

        for i, row in enumerate(reader, start=2):
            try:
                # Nettoyage et conversion
                tx = {}

                # Colonnes obligatoires
                tx["account_from"] = row["account_from"].strip()
                tx["account_to"]   = row["account_to"].strip()
                tx["amount"]       = float(row["amount"].replace(",", "."))

                # Valider le montant
                if tx["amount"] <= 0 or tx["amount"] > 1_000_000:
                    print(f"⚠️  Ligne {i} ignorée — montant invalide : {tx['amount']}")
                    continue

                # Colonnes optionnelles
                for col, default in OPTIONAL_COLUMNS.items():
                    val = row.get(col, "").strip() if col in headers else ""
                    tx[col] = val if val else default

                # external_id : générer si absent
                if not tx.get("external_id"):
                    tx["external_id"] = str(uuid.uuid4())

                # currency en majuscules
                if tx.get("currency"):
                    tx["currency"] = tx["currency"].upper()

                rows.append(tx)

            except (ValueError, KeyError) as e:
                print(f"⚠️  Ligne {i} ignorée — erreur : {e}")

    return rows


# ── Authentification ───────────────────────────────────────────────────────────

async def get_token(client: httpx.AsyncClient, base_login_url: str) -> str | None:
    try:
        r = await client.post(
            base_login_url,
            data={"username": "admin", "password": "Admin@Sentinel2026!"},
        )
        if r.status_code == 200:
            return r.json().get("access_token")
        print(f"⚠️  Auth échouée ({r.status_code}) — import sans authentification")
    except Exception as e:
        print(f"⚠️  Impossible de joindre l'auth service : {e}")
    return None


# ── Envoi ──────────────────────────────────────────────────────────────────────

async def send_batch(
    client: httpx.AsyncClient,
    transactions: list[dict],
    token: str | None,
    base_url: str,
    delay: float,
) -> tuple[int, int, list[dict]]:
    """
    Envoie les transactions une par une avec un délai entre chaque.
    Retourne (succès, erreurs, résultats).
    """
    success = 0
    errors  = 0
    results = []
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    for i, tx in enumerate(transactions, start=1):
        # Préparer le payload final (supprimer les None)
        payload = {k: v for k, v in tx.items() if v is not None}

        try:
            r = await client.post(
                f"{base_url}/transactions",
                json=payload,
                headers=headers,
                timeout=15.0,
            )

            if r.status_code in (200, 201):
                resp = r.json()
                score = resp.get("fraud_score", 0) or 0
                risk  = resp.get("risk_level", "?") or "?"
                icon  = "🚨" if risk == "critical" else "⚠️" if risk == "high" else "✅"
                print(
                    f"{icon} [{i:04d}/{len(transactions)}] "
                    f"{tx['amount']:>10.2f} {tx.get('currency','EUR')} | "
                    f"{tx.get('country','??')} | "
                    f"score={score:.3f} | {risk}"
                )
                results.append({"tx": tx, "response": resp, "status": "ok"})
                success += 1
            else:
                print(f"❌ [{i:04d}] HTTP {r.status_code} — {tx['account_from']} → {tx['account_to']}")
                results.append({"tx": tx, "response": None, "status": "error", "code": r.status_code})
                errors += 1

        except httpx.ConnectError:
            print(f"❌ [{i:04d}] Connexion refusée — {base_url} est-il démarré ?")
            errors += 1
            break
        except Exception as e:
            print(f"❌ [{i:04d}] Erreur : {e}")
            errors += 1

        if delay > 0:
            await asyncio.sleep(delay)

    return success, errors, results


# ── Point d'entrée ─────────────────────────────────────────────────────────────

async def run(file: str, url: str, delay: float, dry_run: bool):
    global BASE_URL
    BASE_URL = url

    print(f"\n📂 SENTINEL — Import CSV")
    print(f"   Fichier : {file}")
    print(f"   URL     : {url}")
    print(f"   Délai   : {delay}s entre chaque transaction")
    if dry_run:
        print(f"   Mode    : DRY RUN (aucune transaction envoyée)\n")
    else:
        print()

    # Lecture CSV
    transactions = read_csv(file)
    if not transactions:
        return

    print(f"✅ {len(transactions)} transactions lues depuis le CSV\n")

    # Aperçu
    print("Aperçu des 3 premières lignes :")
    for tx in transactions[:3]:
        print(f"   {tx['account_from']} → {tx['account_to']} | {tx['amount']} {tx.get('currency','EUR')} | {tx.get('country','?')}")
    print()

    if dry_run:
        print("✅ Dry run terminé — aucune transaction envoyée.")
        return

    # Envoi
    async with httpx.AsyncClient() as client:
        token = await get_token(client, LOGIN_URL)
        if token:
            print("✅ Authentifié\n")

        success, errors, results = await send_batch(
            client, transactions, token, url, delay
        )

    # Résumé final
    total = len(transactions)
    fraud_detected = sum(
        1 for r in results
        if r.get("response") and r["response"].get("risk_level") in ("high", "critical")
    )
    print(f"\n{'='*50}")
    print(f"  RÉSUMÉ IMPORT")
    print(f"{'='*50}")
    print(f"  Total lu        : {total}")
    print(f"  ✅ Envoyées     : {success}")
    print(f"  ❌ Erreurs      : {errors}")
    print(f"  🚨 Risque élevé : {fraud_detected}")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sentinel — Import CSV de transactions")
    parser.add_argument("--file",            default="sample_transactions.csv", help="Chemin vers le CSV")
    parser.add_argument("--url",             default="http://localhost:8002",   help="URL Transaction Service")
    parser.add_argument("--delay",           type=float, default=0.2,           help="Délai entre transactions (secondes)")
    parser.add_argument("--dry-run",         action="store_true",               help="Lire le CSV sans envoyer")
    parser.add_argument("--generate-sample", action="store_true",               help="Générer un CSV d'exemple")
    args = parser.parse_args()

    if args.generate_sample:
        generate_sample_csv()
    else:
        asyncio.run(run(
            file=args.file,
            url=args.url,
            delay=args.delay,
            dry_run=args.dry_run,
        ))