#!/bin/bash
# =============================================================
#  SENTINEL-FRAUD-SOC v2 — Script de démarrage
#  Usage : ./start.sh [up|down|logs|status|reset]
# =============================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info()    { echo -e "${BLUE}[INFO]${NC}  $1"; }
success() { echo -e "${GREEN}[OK]${NC}    $1"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $1"; }
error()   { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

banner() {
  echo ""
  echo -e "${BLUE}╔══════════════════════════════════════════╗${NC}"
  echo -e "${BLUE}║    SENTINEL-FRAUD-SOC v2  🛡️              ║${NC}"
  echo -e "${BLUE}║    Plateforme Anti-Fraude Bancaire        ║${NC}"
  echo -e "${BLUE}╚══════════════════════════════════════════╝${NC}"
  echo ""
}

check_env() {
  if [ ! -f ".env" ]; then
    warn "Fichier .env introuvable — copie de .env.example"
    cp .env.example .env
    warn "Éditez .env avec vos vraies clés API avant le lancement en prod !"
  fi
}

check_deps() {
  command -v docker >/dev/null 2>&1 || error "Docker n'est pas installé"
  command -v docker-compose >/dev/null 2>&1 || \
    docker compose version >/dev/null 2>&1 || \
    error "Docker Compose n'est pas installé"
  success "Docker et Docker Compose détectés"
}

create_dirs() {
  info "Création de la structure des dossiers..."
  mkdir -p services/{auth,transaction,biometric,ml,graph,alert}
  mkdir -p infra/{nginx/conf.d,nginx/certs,postgres,prometheus,grafana/{provisioning,dashboards}}
  mkdir -p frontend/src
  mkdir -p models
  mkdir -p secrets
  echo "*.json" > secrets/.gitignore
  success "Structure de dossiers créée"
}

up() {
  info "Démarrage de l'infrastructure (Kafka, Postgres, Redis, Neo4j)..."
  docker compose up -d zookeeper kafka postgres redis neo4j elasticsearch

  info "Attente de la santé des services infra (30s)..."
  sleep 30

  info "Démarrage des micro-services..."
  docker compose up -d auth-service transaction-service biometric-service \
    ml-service graph-service alert-service

  info "Démarrage du gateway et du frontend..."
  docker compose up -d api-gateway frontend

  info "Démarrage de l'observabilité..."
  docker compose up -d prometheus grafana kibana kafka-ui

  echo ""
  success "Tous les services sont démarrés ! 🚀"
  print_urls
}

down() {
  info "Arrêt de tous les services..."
  docker compose down
  success "Services arrêtés"
}

reset() {
  warn "Cette opération supprime TOUTES les données (volumes). Continuer ? [y/N]"
  read -r answer
  [ "$answer" = "y" ] || { info "Annulé"; exit 0; }
  docker compose down -v --remove-orphans
  success "Environnement réinitialisé"
}

logs() {
  SERVICE=${2:-""}
  docker compose logs -f $SERVICE
}

status() {
  docker compose ps
}

print_urls() {
  echo ""
  echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo -e "${YELLOW}  Interfaces disponibles :${NC}"
  echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo -e "  🖥️  Dashboard SOC         →  ${GREEN}http://localhost:3000${NC}"
  echo -e "  🔀  API Gateway           →  ${GREEN}http://localhost:80${NC}"
  echo -e "  🔐  Auth Service          →  ${GREEN}http://localhost:8001/docs${NC}"
  echo -e "  💳  Transaction Service   →  ${GREEN}http://localhost:8002/docs${NC}"
  echo -e "  👆  Biometric Service     →  ${GREEN}http://localhost:8003/docs${NC}"
  echo -e "  🤖  ML Service            →  ${GREEN}http://localhost:8004/docs${NC}"
  echo -e "  🕸️  Graph Service          →  ${GREEN}http://localhost:8005/docs${NC}"
  echo -e "  🔔  Alert Service         →  ${GREEN}http://localhost:8006/docs${NC}"
  echo -e "  📊  Grafana               →  ${GREEN}http://localhost:3001${NC}"
  echo -e "  🔍  Kibana                →  ${GREEN}http://localhost:5601${NC}"
  echo -e "  📨  Kafka UI              →  ${GREEN}http://localhost:8090${NC}"
  echo -e "  🗄️  Neo4j Browser          →  ${GREEN}http://localhost:7474${NC}"
  echo -e "  📡  Prometheus            →  ${GREEN}http://localhost:9090${NC}"
  echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo ""
}

banner
check_deps
check_env

case "${1:-up}" in
  up)     create_dirs && up ;;
  down)   down ;;
  reset)  reset ;;
  logs)   logs "$@" ;;
  status) status ;;
  urls)   print_urls ;;
  *)      echo "Usage: $0 [up|down|logs|status|reset|urls]" ;;
esac
