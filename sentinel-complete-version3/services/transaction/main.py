import asyncio
import structlog
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from config import get_settings
from database import engine, close_redis, get_redis
from kafka_client import get_producer, close_producer, consume_biometric_events
from models import Base
from router import router

log = structlog.get_logger()
settings = get_settings()

# ─────────────────────────────────────────────────────────
#  GESTIONNAIRE DES CONNEXIONS WEBSOCKET
# ─────────────────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        log.info("websocket_connected", total=len(self.active_connections))

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        log.info("websocket_disconnected", total=len(self.active_connections))

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                log.error("websocket_broadcast_error", error=str(e))

manager = ConnectionManager()

# ─────────────────────────────────────────────────────────
#  Callback : mise à jour biométrique en BDD
# ─────────────────────────────────────────────────────────
async def update_biometric_score(transaction_id: str, bot_score: float, is_bot: bool):
    from sqlalchemy import update as sa_update
    from database import AsyncSessionLocal
    from models import TransactionORM

    async with AsyncSessionLocal() as db:
        await db.execute(
            sa_update(TransactionORM)
            .where(TransactionORM.id == transaction_id)
            .values(biometric_score=bot_score, is_bot=is_bot)
        )
        await db.commit()
    log.debug("biometric_score_updated", transaction_id=transaction_id, bot_score=bot_score)

# ─────────────────────────────────────────────────────────
#  Lifespan — démarrage / arrêt propre
# ─────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("sentinel_transaction_service_starting", version="2.0", port=settings.service_port)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("database_tables_ready")

    await get_producer()
    await get_redis()

    biometric_task = asyncio.create_task(
        consume_biometric_events(update_biometric_score)
    )
    log.info("background_tasks_started")

    yield

    biometric_task.cancel()
    try:
        await biometric_task
    except asyncio.CancelledError:
        pass

    await close_producer()
    await close_redis()
    log.info("sentinel_transaction_service_stopped")

# ─────────────────────────────────────────────────────────
#  Application FastAPI
# ─────────────────────────────────────────────────────────
app = FastAPI(
    title="Sentinel Transaction Engine",
    description="Micro-service d'ingestion, scoring et publication des transactions",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:80"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Instrumentator().instrument(app).expose(app, endpoint="/metrics")

# Routes
app.include_router(router, prefix="/transactions", tags=["transactions"])

# ─────────────────────────────────────────────────────────
#  Endpoints WebSocket & Health
# ─────────────────────────────────────────────────────────

@app.websocket("/ws/transactions")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "service": settings.service_name, "version": "2.0.0"}

@app.get("/", tags=["system"])
async def root():
    return {"service": "Sentinel Transaction Engine", "version": "2.0.0", "docs": "/docs"}