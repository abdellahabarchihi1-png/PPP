import asyncio
import json
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, update
import structlog

from config import get_settings
from database import get_db, get_redis
from kafka_client import publish_transaction_event, publish_alert_event
from models import (
    TransactionCreate, TransactionResponse, TransactionORM,
    TransactionStatusUpdate, TransactionListResponse, FraudExplanation
)
from scoring import score_transaction

log = structlog.get_logger()
settings = get_settings()
router = APIRouter()

# ─────────────────────────────────────────
#  Gestionnaire WebSocket (connexions actives)
# ─────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
        log.info("ws_client_connected", total=len(self.active))

    def disconnect(self, ws: WebSocket):
        self.active.remove(ws)
        log.info("ws_client_disconnected", total=len(self.active))

    async def broadcast(self, data: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.remove(ws)


manager = ConnectionManager()


# ─────────────────────────────────────────
#  POST /transactions — Créer & scorer
# ─────────────────────────────────────────

@router.post("/", response_model=TransactionResponse, status_code=201)
async def create_transaction(
    payload: TransactionCreate,
    db: AsyncSession = Depends(get_db),
):
    # Validation métier : comptes différents
    if payload.account_from == payload.account_to:
        raise HTTPException(400, "Le compte source et destination ne peuvent pas être identiques")

    transaction_id = str(uuid4())

    # ── 1. Scoring ML (avec fallback) ─────
    score_result = await score_transaction({
        "transaction_id": transaction_id,
        "amount":         float(payload.amount),
        "currency":       payload.currency,
        "account_from":   payload.account_from,
        "account_to":     payload.account_to,
        "country":        payload.country,
        "ip_address":     payload.ip_address,
        "channel":        payload.channel,
        "metadata":       payload.metadata or {},
    })

    fraud_score  = score_result["fraud_score"]
    risk_level   = score_result["risk_level"]
    explanation  = score_result.get("explanation")

    # ── 2. Statut automatique ─────────────
    status = "blocked" if fraud_score >= settings.fraud_threshold_critical else "pending"

    # ── 3. Persistance PostgreSQL ─────────
    tx = TransactionORM(
        id               = transaction_id,
        external_id      = payload.external_id,
        account_from     = payload.account_from,
        account_to       = payload.account_to,
        amount           = payload.amount,
        currency         = payload.currency,
        transaction_type = payload.transaction_type,
        ip_address       = payload.ip_address,
        country          = payload.country,
        device_id        = payload.device_id,
        channel          = payload.channel,
        fraud_score      = fraud_score,
        risk_level       = risk_level,
        status           = status,
        metadata_        = payload.metadata or {},
        processed_at     = datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)

    # ── 4. Publication Kafka ──────────────
    kafka_payload = {
        "transaction_id": transaction_id,
        "account_from":   payload.account_from,
        "account_to":     payload.account_to,
        "amount":         float(payload.amount),
        "currency":       payload.currency,
        "country":        payload.country,
        "ip_address":     payload.ip_address,
        "device_id":      payload.device_id,
        "channel":        payload.channel,
        "fraud_score":    fraud_score,
        "risk_level":     risk_level,
        "metadata":       payload.metadata or {},
    }
    await publish_transaction_event(transaction_id, kafka_payload)

    # ── 5. Alerte Kafka si score élevé ────
    if fraud_score >= settings.fraud_threshold_high:
        await publish_alert_event(transaction_id, {
            "transaction_id": transaction_id,
            "fraud_score":    fraud_score,
            "risk_level":     risk_level,
            "account_from":   payload.account_from,
            "amount":         float(payload.amount),
            "currency":       payload.currency,
        })

    # ── 6. Broadcast WebSocket ────────────
    ws_event = {
        "event":          "transaction.scored",
        "transaction_id": transaction_id,
        "account_from":   payload.account_from,
        "account_to":     payload.account_to,
        "amount":         float(payload.amount),
        "currency":       payload.currency,
        "fraud_score":    round(fraud_score, 4),
        "risk_level":     risk_level,
        "status":         status,
        "timestamp":      datetime.now(timezone.utc).isoformat(),
    }
    await manager.broadcast(ws_event)

    log.info("transaction_processed",
             id=transaction_id,
             fraud_score=fraud_score,
             risk_level=risk_level,
             status=status,
             source=score_result.get("source"))

    # ── 7. Réponse ─────────────────────────
    expl_obj = None
    if explanation:
        expl_obj = FraudExplanation(
            top_features=explanation.get("top_features", []),
            explanation_text=explanation.get("explanation_text", ""),
            model_version=explanation.get("model_version", "unknown"),
        )

    return TransactionResponse(
        id=tx.id,
        external_id=tx.external_id,
        account_from=tx.account_from,
        account_to=tx.account_to,
        amount=float(tx.amount),
        currency=tx.currency,
        fraud_score=tx.fraud_score,
        risk_level=tx.risk_level,
        status=tx.status,
        biometric_score=tx.biometric_score,
        is_bot=tx.is_bot,
        explanation=expl_obj,
        created_at=tx.created_at,
    )


# ─────────────────────────────────────────
#  GET /transactions — Liste paginée
# ─────────────────────────────────────────

@router.get("/", response_model=TransactionListResponse)
async def list_transactions(
    page:       int            = Query(1, ge=1),
    page_size:  int            = Query(20, ge=1, le=100),
    risk_level: Optional[str]  = Query(None),
    status:     Optional[str]  = Query(None),
    min_score:  Optional[float]= Query(None, ge=0, le=1),
    db: AsyncSession = Depends(get_db),
):
    query = select(TransactionORM)

    if risk_level:
        query = query.where(TransactionORM.risk_level == risk_level)
    if status:
        query = query.where(TransactionORM.status == status)
    if min_score is not None:
        query = query.where(TransactionORM.fraud_score >= min_score)

    # Total
    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar_one()

    # Données
    query = query.order_by(desc(TransactionORM.created_at))
    query = query.offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(query)).scalars().all()

    return TransactionListResponse(
        total=total,
        page=page,
        page_size=page_size,
        transactions=[
            TransactionResponse(
                id=r.id,
                external_id=r.external_id,
                account_from=r.account_from,
                account_to=r.account_to,
                amount=float(r.amount),
                currency=r.currency,
                fraud_score=r.fraud_score,
                risk_level=r.risk_level,
                status=r.status,
                biometric_score=r.biometric_score,
                is_bot=r.is_bot,
                created_at=r.created_at,
            )
            for r in rows
        ],
    )


# ─────────────────────────────────────────
#  GET /transactions/{id} — Détail
# ─────────────────────────────────────────

@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: str,
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(TransactionORM).where(TransactionORM.id == transaction_id)
    )).scalar_one_or_none()

    if not row:
        raise HTTPException(404, f"Transaction {transaction_id} introuvable")

    return TransactionResponse(
        id=row.id,
        external_id=row.external_id,
        account_from=row.account_from,
        account_to=row.account_to,
        amount=float(row.amount),
        currency=row.currency,
        fraud_score=row.fraud_score,
        risk_level=row.risk_level,
        status=row.status,
        biometric_score=row.biometric_score,
        is_bot=row.is_bot,
        created_at=row.created_at,
    )


# ─────────────────────────────────────────
#  PATCH /transactions/{id}/status — Décision analyste
# ─────────────────────────────────────────

@router.patch("/{transaction_id}/status", response_model=TransactionResponse)
async def update_transaction_status(
    transaction_id: str,
    payload: TransactionStatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(TransactionORM).where(TransactionORM.id == transaction_id)
    )).scalar_one_or_none()

    if not row:
        raise HTTPException(404, f"Transaction {transaction_id} introuvable")

    await db.execute(
        update(TransactionORM)
        .where(TransactionORM.id == transaction_id)
        .values(status=payload.status)
    )
    await db.commit()
    await db.refresh(row)

    # Broadcast décision analyste
    await manager.broadcast({
        "event":          "transaction.status_updated",
        "transaction_id": transaction_id,
        "new_status":     payload.status,
        "reason":         payload.reason,
        "timestamp":      datetime.now(timezone.utc).isoformat(),
    })

    log.info("transaction_status_updated",
             id=transaction_id,
             new_status=payload.status)

    return TransactionResponse(
        id=row.id,
        external_id=row.external_id,
        account_from=row.account_from,
        account_to=row.account_to,
        amount=float(row.amount),
        currency=row.currency,
        fraud_score=row.fraud_score,
        risk_level=row.risk_level,
        status=row.status,
        biometric_score=row.biometric_score,
        is_bot=row.is_bot,
        created_at=row.created_at,
    )


# ─────────────────────────────────────────
#  GET /stats — KPIs pour le dashboard
# ─────────────────────────────────────────

@router.get("/stats/summary")
async def get_stats(db: AsyncSession = Depends(get_db)):
    total = (await db.execute(
        select(func.count()).select_from(TransactionORM)
    )).scalar_one()

    by_risk = {}
    for level in ("low", "medium", "high", "critical"):
        count = (await db.execute(
            select(func.count()).select_from(TransactionORM)
            .where(TransactionORM.risk_level == level)
        )).scalar_one()
        by_risk[level] = count

    blocked = (await db.execute(
        select(func.count()).select_from(TransactionORM)
        .where(TransactionORM.status == "blocked")
    )).scalar_one()

    avg_score = (await db.execute(
        select(func.avg(TransactionORM.fraud_score))
        .select_from(TransactionORM)
    )).scalar_one()

    return {
        "total_transactions": total,
        "by_risk_level":      by_risk,
        "total_blocked":      blocked,
        "avg_fraud_score":    round(float(avg_score or 0), 4),
        "active_ws_clients":  len(manager.active),
    }


# ─────────────────────────────────────────
#  WebSocket /ws — Flux temps réel
# ─────────────────────────────────────────

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Ping de keepalive toutes les 30s
            await asyncio.sleep(30)
            await websocket.send_json({"event": "ping"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
