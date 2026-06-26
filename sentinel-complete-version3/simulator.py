import time
import random
import requests
from datetime import datetime

# Configuration de la cible (à adapter selon ton port FastAPI)
API_URL = "http://localhost:8002/transactions/"

COUNTRIES = ["FR", "MA", "US", "GB", "DE", "CA", "CH", "LU"]
COMPTES_SUSPECTS = ["FR763000100020003000400099", "MA650010203040506070809011"]

def generate_mock_transaction():
    # Déterminer aléatoirement le scénario (Fraude ou Légitime)
    scenario = random.choices(["legit", "suspect", "critical_fraud"], weights=[80, 15, 5], k=1)[0]
    
    source = f"FR76{random.randint(10000, 99999)}000200030004{random.randint(1000, 9999)}"
    dest = f"MA650010{random.randint(1000, 9999)}405060708090{random.randint(10, 99)}"
    country = random.choice(COUNTRIES)
    hour_utc = datetime.utcnow().hour
    
    shap_explanations = []

    if scenario == "legit":
        amount = round(random.uniform(5.0, 450.0), 2)
        fraud_score = round(random.uniform(0.01, 0.35), 2)
        risk_level = "low" if fraud_score < 0.15 else "medium"
        shap_explanations = [
            {"description": "Montant inférieur au panier moyen", "contribution": -0.12},
            {"description": "Historique de l'appareil de confiance", "contribution": -0.08},
            {"description": "Heure habituelle de transaction", "contribution": -0.04}
        ]

    elif scenario == "suspect":
        amount = round(random.uniform(1200.0, 4900.0), 2)
        fraud_score = round(random.uniform(0.60, 0.82), 2)
        risk_level = "high"
        country = random.choice(["US", "CA", "GB"]) # Changement géographique temporaire
        shap_explanations = [
            {"description": "Pic de montant inhabituel pour ce compte", "contribution": 0.28},
            {"description": "Changement de localisation IP rapide (Vitesse)", "contribution": 0.19},
            {"description": "Nouvel appareil non répertorié", "contribution": 0.11}
        ]

    else: # critical_fraud
        amount = round(random.uniform(7500.0, 25000.0), 2)
        source = random.choice(COMPTES_SUSPECTS) # Utilisation d'une liste noire
        fraud_score = round(random.uniform(0.85, 0.99), 2)
        risk_level = "critical"
        shap_explanations = [
            {"description": "Compte émetteur identifié sur Liste Noire SOC", "contribution": 0.45},
            {"description": "Montant extrême nécessitant double facteur", "contribution": 0.22},
            {"description": "Tentatives de virements multiples en < 1 min", "contribution": 0.18}
        ]

    return {
        "source_account": source,
        "destination_account": dest,
        "amount": amount,
        "country": country,
        "risk_level": risk_level,
        "fraud_score": fraud_score,
        "status": "pending",
        "model_used": "RandomForest_v1_Prod",
        "hour_utc": hour_utc,
        "shap_explanations": shap_explanations
    }

def main():
    print("🚀 Démarrage du simulateur Sentinel Fraud Traffic...")
    print(f"📡 Transmission vers : {API_URL}")
    print("--------------------------------------------------")
    
    while True:
        tx_data = generate_mock_transaction()
        try:
            response = requests.post(API_URL, json=tx_data)
            if response.status_code == 201:
                print(f"✅ Tx Envoyée | {tx_data['risk_level'].upper()} | {tx_data['amount']}€ | Score: {int(tx_data['fraud_score']*100)}%")
            else:
                print(f"❌ Erreur API ({response.status_code}): {response.text}")
        except requests.exceptions.ConnectionError:
            print("⚠️ Impossible de joindre le serveur FastAPI. Vérifie qu'il est bien démarré.")
        
        # Intervalle aléatoire entre 1 et 4 secondes pour simuler un vrai comportement utilisateur
        time.sleep(random.uniform(1.0, 4.0))

if __name__ == "__main__":
    main()