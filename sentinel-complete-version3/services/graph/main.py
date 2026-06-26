"""
Graph Service — Neo4j
Détection de Fraud Rings via analyse de graphe
"""
import asyncio
import json
import structlog
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from neo4j import AsyncGraphDatabase, AsyncDriver
from aiokafka import AIOKafkaConsumer
from pydantic import BaseModel
from pydantic_settings import BaseSettings
from prometheus_fastapi_instrumentator import Instrumentator

log = structlog.get_logger()


# ── Config ────────────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    service_port: int = 8005
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "neo4j_secret_2026"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic_transactions: str = "transactions"
    kafka_group_id: str = "graph-service-group"
    fraud_ring_min_cycle: int = 3       # Cycle min pour considérer un fraud ring
    fraud_ring_velocity_minutes: int = 60  # Fenêtre de temps pour détecter la vélocité

    class Config:
        env_file = ".env"


settings = Settings()


# ── Schémas ────────────────────────────────────────────────────────────────────

class GraphNode(BaseModel):
    id: str
    type: str  # account | ip | device
    properties: dict


class GraphRelation(BaseModel):
    source: str
    target: str
    type: str
    properties: dict


class FraudRingResult(BaseModel):
    ring_id: str
    accounts: list[str]
    transaction_count: int
    total_amount: float
    risk_score: float
    detection_type: str  # cycle | velocity | shared_ip | star_pattern


class AccountGraphResponse(BaseModel):
    account_id: str
    nodes: list[dict]
    relationships: list[dict]
    fraud_rings: list[FraudRingResult]
    risk_score: float


# ── Neo4j Repository ──────────────────────────────────────────────────────────

class GraphRepository:
    def __init__(self, driver: AsyncDriver):
        self.driver = driver

    async def ingest_transaction(self, tx_data: dict):
        """
        Crée les noeuds et relations dans Neo4j pour une transaction.
        Structure :
          (Account)-[:SENT {amount, ts, tx_id, score}]->(Account)
          (IP)-[:USED_BY]->(Account)
        """
        cypher = """
        MERGE (src:Account {id: $source})
          ON CREATE SET src.created_at = datetime(), src.total_sent = 0, src.fraud_count = 0
        MERGE (dst:Account {id: $destination})
          ON CREATE SET dst.created_at = datetime(), dst.total_received = 0

        CREATE (src)-[:SENT {
          tx_id:      $tx_id,
          amount:     $amount,
          score:      $score,
          risk_level: $risk_level,
          country:    $country,
          hour_utc:   $hour_utc,
          ts:         datetime($timestamp)
        }]->(dst)

        SET src.total_sent    = coalesce(src.total_sent, 0) + $amount
        SET src.last_tx_at    = datetime($timestamp)
        SET dst.total_received = coalesce(dst.total_received, 0) + $amount

        WITH src
        FOREACH (_ IN CASE WHEN $score >= 0.75 THEN [1] ELSE [] END |
          SET src.fraud_count = coalesce(src.fraud_count, 0) + 1
        )
        """
        async with self.driver.session() as session:
            await session.run(cypher, **tx_data)

        # Lier l'IP si fournie
        if tx_data.get("ip_address"):
            await self._link_ip(tx_data["source"], tx_data["ip_address"], tx_data["timestamp"])

    async def _link_ip(self, account_id: str, ip: str, timestamp: str):
        cypher = """
        MERGE (ip:IP {address: $ip})
        MERGE (acc:Account {id: $account_id})
        MERGE (ip)-[r:USED_BY]->(acc)
          ON CREATE SET r.first_seen = datetime($timestamp)
        SET r.last_seen = datetime($timestamp)
        """
        async with self.driver.session() as session:
            await session.run(cypher, ip=ip, account_id=account_id, timestamp=timestamp)

    async def detect_fraud_rings(self, account_id: str) -> list[FraudRingResult]:
        """Lance toutes les détections de fraud rings pour un compte."""
        results = []
        results += await self._detect_cycles(account_id)
        results += await self._detect_shared_ip(account_id)
        results += await self._detect_velocity(account_id)
        results += await self._detect_star_pattern(account_id)
        return results

    async def _detect_cycles(self, account_id: str) -> list[FraudRingResult]:
        """Détecte les cycles de transactions (A→B→C→A)."""
        cypher = """
        MATCH path = (start:Account {id: $account_id})-[:SENT*2..6]->(start)
        WITH path, [node IN nodes(path) | node.id] AS account_ids,
             [rel IN relationships(path) | rel.amount] AS amounts
        RETURN account_ids,
               size(account_ids) - 1 AS cycle_length,
               reduce(s=0, a IN amounts | s + a) AS total_amount,
               size([rel IN relationships(path) WHERE rel.score >= 0.75]) AS high_risk_count
        LIMIT 10
        """
        rings = []
        async with self.driver.session() as session:
            result = await session.run(cypher, account_id=account_id)
            async for record in result:
                accounts = list(set(record["account_ids"]))
                risk_score = min(1.0, 0.5 + 0.1 * record["cycle_length"]
                                 + 0.1 * record["high_risk_count"])
                rings.append(FraudRingResult(
                    ring_id=f"cycle-{'-'.join(sorted(accounts)[:3])}",
                    accounts=accounts,
                    transaction_count=record["cycle_length"],
                    total_amount=float(record["total_amount"]),
                    risk_score=round(risk_score, 3),
                    detection_type="cycle",
                ))
        return rings

    async def _detect_shared_ip(self, account_id: str) -> list[FraudRingResult]:
        """Détecte des comptes partageant la même IP (mule accounts)."""
        cypher = """
        MATCH (ip:IP)-[:USED_BY]->(acc1:Account {id: $account_id})
        MATCH (ip)-[:USED_BY]->(acc2:Account)
        WHERE acc2.id <> $account_id
        WITH ip.address AS shared_ip, collect(DISTINCT acc2.id) AS linked_accounts
        WHERE size(linked_accounts) >= 2
        RETURN shared_ip, linked_accounts, size(linked_accounts) AS count
        LIMIT 5
        """
        rings = []
        async with self.driver.session() as session:
            result = await session.run(cypher, account_id=account_id)
            async for record in result:
                accounts = [account_id] + record["linked_accounts"]
                rings.append(FraudRingResult(
                    ring_id=f"shared-ip-{record['shared_ip'].replace('.', '-')}",
                    accounts=accounts,
                    transaction_count=0,
                    total_amount=0.0,
                    risk_score=round(min(1.0, 0.4 + 0.1 * record["count"]), 3),
                    detection_type="shared_ip",
                ))
        return rings

    async def _detect_velocity(self, account_id: str) -> list[FraudRingResult]:
        """Détecte une vélocité anormale (nombreuses txs en peu de temps)."""
        cypher = """
        MATCH (src:Account {id: $account_id})-[r:SENT]->(dst:Account)
        WHERE r.ts >= datetime() - duration({minutes: $window_minutes})
        WITH dst.id AS dest_id, count(r) AS tx_count, sum(r.amount) AS total
        WHERE tx_count >= 5
        RETURN collect(dest_id) AS destinations, sum(tx_count) AS total_count,
               sum(total) AS total_amount
        """
        rings = []
        async with self.driver.session() as session:
            result = await session.run(cypher, account_id=account_id,
                                       window_minutes=settings.fraud_ring_velocity_minutes)
            async for record in result:
                if record["total_count"] and record["total_count"] >= 5:
                    rings.append(FraudRingResult(
                        ring_id=f"velocity-{account_id}",
                        accounts=[account_id] + list(record["destinations"]),
                        transaction_count=int(record["total_count"]),
                        total_amount=float(record["total_amount"]),
                        risk_score=min(1.0, 0.3 + 0.05 * int(record["total_count"])),
                        detection_type="velocity",
                    ))
        return rings

    async def _detect_star_pattern(self, account_id: str) -> list[FraudRingResult]:
        """Détecte un pattern 'étoile' : un seul compte reçoit de nombreux expéditeurs (smurfing)."""
        cypher = """
        MATCH (src:Account)-[r:SENT]->(center:Account {id: $account_id})
        WHERE r.ts >= datetime() - duration({hours: 24})
        WITH count(DISTINCT src) AS sender_count, sum(r.amount) AS total_received
        WHERE sender_count >= 10
        RETURN sender_count, total_received
        """
        rings = []
        async with self.driver.session() as session:
            result = await session.run(cypher, account_id=account_id)
            async for record in result:
                rings.append(FraudRingResult(
                    ring_id=f"star-{account_id}",
                    accounts=[account_id],
                    transaction_count=int(record["sender_count"]),
                    total_amount=float(record["total_received"]),
                    risk_score=min(1.0, 0.4 + 0.02 * int(record["sender_count"])),
                    detection_type="star_pattern",
                ))
        return rings

    async def get_account_subgraph(self, account_id: str, depth: int = 2) -> dict:
        """Récupère le sous-graphe autour d'un compte pour la visualisation."""
        cypher = """
        MATCH path = (start:Account {id: $account_id})-[:SENT*1..$depth]-(other:Account)
        WITH nodes(path) AS ns, relationships(path) AS rels
        UNWIND ns AS n
        WITH collect(DISTINCT {id: n.id, type: 'account', fraud_count: n.fraud_count}) AS nodes,
             rels
        UNWIND rels AS r
        RETURN nodes,
               collect(DISTINCT {
                 source: startNode(r).id,
                 target: endNode(r).id,
                 tx_id: r.tx_id,
                 amount: r.amount,
                 score: r.score
               }) AS edges
        """
        async with self.driver.session() as session:
            result = await session.run(cypher, account_id=account_id, depth=depth)
            record = await result.single()
            if not record:
                return {"nodes": [], "relationships": []}
            return {
                "nodes": record["nodes"],
                "relationships": record["edges"],
            }

    async def create_indexes(self):
        """Crée les index Neo4j au démarrage."""
        indexes = [
            "CREATE INDEX account_id IF NOT EXISTS FOR (a:Account) ON (a.id)",
            "CREATE INDEX ip_address IF NOT EXISTS FOR (i:IP) ON (i.address)",
        ]
        async with self.driver.session() as session:
            for idx in indexes:
                await session.run(idx)
        log.info("neo4j_indexes_created")


# ── Kafka Consumer ─────────────────────────────────────────────────────────────

async def kafka_consumer_loop(repo: GraphRepository):
    consumer = AIOKafkaConsumer(
        settings.kafka_topic_transactions,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_group_id,
        auto_offset_reset="latest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    for attempt in range(10):
        try:
            await consumer.start()
            log.info("graph_kafka_consumer_started")
            break
        except Exception as e:
            log.warning("graph_kafka_retry", attempt=attempt + 1, error=str(e))
            await asyncio.sleep(5)
    else:
        log.error("graph_kafka_failed")
        return

    try:
        async for msg in consumer:
            tx = msg.value
            try:
                await repo.ingest_transaction({
                    "tx_id":       tx.get("id", ""),
                    "source":      tx.get("source_account", ""),
                    "destination": tx.get("destination_account", ""),
                    "amount":      float(tx.get("amount", 0)),
                    "score":       float(tx.get("fraud_score", 0)),
                    "risk_level":  tx.get("risk_level", "low"),
                    "country":     tx.get("country", ""),
                    "hour_utc":    int(tx.get("hour_utc", 0)),
                    "timestamp":   tx.get("created_at", "2026-01-01T00:00:00Z"),
                    "ip_address":  tx.get("ip_address"),
                })
            except Exception as e:
                log.warning("graph_ingest_error", tx_id=tx.get("id"), error=str(e))
    except asyncio.CancelledError:
        pass
    finally:
        await consumer.stop()


# ── App ────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("graph_service_starting")
    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    repo = GraphRepository(driver)
    app.state.repo = repo

    # Index Neo4j
    for attempt in range(10):
        try:
            await repo.create_indexes()
            break
        except Exception as e:
            log.warning("neo4j_not_ready", attempt=attempt + 1, error=str(e))
            await asyncio.sleep(5)

    kafka_task = asyncio.create_task(kafka_consumer_loop(repo))
    log.info("graph_service_ready")
    yield
    kafka_task.cancel()
    await driver.close()
    log.info("graph_service_stopped")


app = FastAPI(title="SENTINEL — Graph Service", version="2.0.0", lifespan=lifespan)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


# ── Endpoints ──────────────────────────────────────────────────────────────────

@app.get("/graph/{account_id}", response_model=AccountGraphResponse)
async def get_account_graph(account_id: str, depth: int = 2):
    """Retourne le graphe autour d'un compte + détection de fraud rings."""
    repo: GraphRepository = app.state.repo
    subgraph = await repo.get_account_subgraph(account_id, depth=min(depth, 4))
    fraud_rings = await repo.detect_fraud_rings(account_id)

    risk_score = max((r.risk_score for r in fraud_rings), default=0.0)

    return AccountGraphResponse(
        account_id=account_id,
        nodes=subgraph["nodes"],
        relationships=subgraph["relationships"],
        fraud_rings=fraud_rings,
        risk_score=round(risk_score, 3),
    )


@app.get("/fraud-rings")
async def list_fraud_rings(min_risk: float = 0.7, limit: int = 50):
    """Liste les fraud rings détectés à travers tout le graphe."""
    repo: GraphRepository = app.state.repo
    cypher = """
    MATCH (a:Account)
    WHERE a.fraud_count >= 3
    RETURN a.id AS account_id, a.fraud_count AS fraud_count,
           a.total_sent AS total_sent
    ORDER BY a.fraud_count DESC
    LIMIT $limit
    """
    async with repo.driver.session() as session:
        result = await session.run(cypher, limit=limit)
        accounts = [dict(r) async for r in result]
    return {"fraud_accounts": accounts, "count": len(accounts)}


@app.post("/graph/ingest")
async def manual_ingest(tx_data: dict):
    """Ingestion manuelle (debug / tests)."""
    repo: GraphRepository = app.state.repo
    await repo.ingest_transaction(tx_data)
    return {"status": "ingested"}


@app.get("/health")
async def health():
    try:
        async with app.state.repo.driver.session() as session:
            await session.run("RETURN 1")
        neo4j_ok = True
    except Exception:
        neo4j_ok = False
    return {"status": "ok" if neo4j_ok else "degraded", "neo4j": neo4j_ok}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.service_port, reload=False)
