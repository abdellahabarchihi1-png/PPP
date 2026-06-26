# SENTINEL-FRAUD-SOC v2 🛡️

Plateforme de détection de fraude bancaire — Architecture Micro-services

## Démarrage rapide

```bash
# 1. Cloner et entrer dans le projet
git clone <repo> && cd sentinel-v2

# 2. Configurer les variables d'environnement
cp .env.example .env
# Éditez .env avec vos clés API

# 3. Démarrer toute la plateforme
chmod +x start.sh && ./start.sh up
```

## Architecture

| Service | Port | Description |
|---|---|---|
| API Gateway (Nginx) | 80 | Routage, rate-limiting, JWT proxy |
| Auth & KYC | 8001 | Authentification, vérification d'identité |
| Transaction Engine | 8002 | Ingestion et scoring des transactions |
| Biometric Service | 8003 | Détection comportementale anti-bot |
| ML Service | 8004 | Random Forest + XGBoost + SHAP |
| Graph Service | 8005 | Neo4j — détection Fraud Rings |
| Alert Service | 8006 | Alertes Email / SMS / Push |
| Frontend React | 3000 | Dashboard SOC |
| Grafana | 3001 | Dashboards métriques |
| Kafka UI | 8090 | Monitoring des topics Kafka |
| Neo4j Browser | 7474 | Exploration du graphe de fraude |
| Kibana | 5601 | Visualisation des logs |
| Prometheus | 9090 | Métriques |

## Commandes utiles

```bash
./start.sh up       # Démarrer tous les services
./start.sh down     # Arrêter
./start.sh logs     # Logs de tous les services
./start.sh logs ml-service  # Logs d'un service spécifique
./start.sh status   # État des containers
./start.sh reset    # Réinitialiser (supprime les volumes !)
./start.sh urls     # Afficher toutes les URLs
```

## Credentials par défaut (dev)

| Service | Utilisateur | Mot de passe |
|---|---|---|
| Dashboard SOC | admin | Admin@Sentinel2026! |
| Grafana | admin | grafana_secret_2026 |
| Neo4j | neo4j | neo4j_secret_2026 |

> **Ne jamais utiliser ces mots de passe en production.**

## Topics Kafka

| Topic | Producteur | Consommateur |
|---|---|---|
| `transactions` | transaction-service | ml-service, graph-service |
| `alerts` | ml-service, graph-service | alert-service |
| `kyc-events` | auth-service | transaction-service |
| `biometric-events` | biometric-service | ml-service |

## Étapes de développement suivantes

- [ ] Implémenter les Dockerfiles de chaque service
- [ ] Coder le Transaction Engine avec Kafka producer
- [ ] Intégrer SHAP dans le ML Service
- [ ] Ajouter les requêtes Cypher pour les Fraud Rings
- [ ] Pipeline CI/CD GitHub Actions
