"""
SENTINEL — Biometric Service
WebSocket collecte comportementale → scoring bot → Kafka biometric-events
Port 8003
"""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Optional

import structlog
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from aiokafka import AIOKafkaProducer
from pydantic import BaseModel
from prometheus_fastapi_instrumentator import Instrumentator

from config import get_settings
from bio_engine import BotDetector
from models import BiometricBatch, BiometricScore, SessionStats

log = structlog.get_logger()
settings = get_settings()

# ── Session store (in-memory + Redis optionnel) ───────────────────────────────

class SessionStore:
    """
    Stocke les événements biométriques par session.
    Chaque session = une connexion WebSocket d'un utilisateur.
    """
    def __init__(self):
        self._sessions: dict[str, dict] = {}

    def get_or_create(self, session_id: str) -> dict:
        if session_id not in self._sessions:
            self._sessions[session_id] = {
                "session_id": session_id,
                "keystrokes": [],
                "mouse_moves": [],
                "mouse_clicks": [],
                "scrolls": [],
                "bot_score": 0.0,
                "is_bot_suspected": False,
                "last_update": datetime.now(timezone.utc).isoformat(),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        return self._sessions[session_id]

    def update(self, session_id: str, batch: dict, score_result: dict):
        session = self.get_or_create(session_id)
        # Garder les 200 derniers événements par type (éviter fuite mémoire)
        session["keystrokes"]   = (session["keystrokes"]   + batch.get("keystrokes", []))[-200:]
        session["mouse_moves"]  = (session["mouse_moves"]  + batch.get("mouse_moves", []))[-200:]
        session["mouse_clicks"] = (session["mouse_clicks"] + batch.get("mouse_clicks", []))[-200:]
        session["scrolls"]      = (session["scrolls"]      + batch.get("scrolls", []))[-200:]
        session["bot_score"]       = score_result["bot_score"]
        session["is_bot_suspected"] = score_result["bot_score"] >= settings.bot_threshold
        session["last_update"]     = datetime.now(timezone.utc).isoformat()

    def get(self, session_id: str) -> Optional[dict]:
        return self._sessions.get(session_id)

    def delete(self, session_id: str):
        self._sessions.pop(session_id, None)

    def all_stats(self) -> list[dict]:
        return [
            {
                "session_id": sid,
                "total_events": (
                    len(s["keystrokes"]) + len(s["mouse_moves"]) +
                    len(s["mouse_clicks"]) + len(s["scrolls"])
                ),
                "keystroke_count":   len(s["keystrokes"]),
                "mouse_move_count":  len(s["mouse_moves"]),
                "mouse_click_count": len(s["mouse_clicks"]),
                "scroll_count":      len(s["scrolls"]),
                "bot_score":         s["bot_score"],
                "is_bot_suspected":  s["is_bot_suspected"],
                "last_update":       s["last_update"],
            }
            for sid, s in self._sessions.items()
        ]


# ── WebSocket manager ─────────────────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, WebSocket] = {}

    async def connect(self, session_id: str, ws: WebSocket):
        await ws.accept()
        self._connections[session_id] = ws
        log.info("ws_connected", session_id=session_id,
                 total=len(self._connections))

    def disconnect(self, session_id: str):
        self._connections.pop(session_id, None)
        log.info("ws_disconnected", session_id=session_id,
                 total=len(self._connections))

    async def send(self, session_id: str, data: dict):
        ws = self._connections.get(session_id)
        if ws:
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(session_id)

    @property
    def active_count(self) -> int:
        return len(self._connections)


# ── App lifespan ───────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("biometric_service_starting", port=settings.service_port)

    app.state.detector      = BotDetector()
    app.state.session_store = SessionStore()
    app.state.ws_manager    = ConnectionManager()

    # Kafka producer
    app.state.kafka_producer = None
    for attempt in range(10):
        try:
            producer = AIOKafkaProducer(
                bootstrap_servers=settings.kafka_bootstrap_servers,
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            )
            await producer.start()
            app.state.kafka_producer = producer
            log.info("biometric_kafka_producer_ready")
            break
        except Exception as e:
            log.warning("biometric_kafka_retry", attempt=attempt + 1, error=str(e))
            await asyncio.sleep(5)

    log.info("biometric_service_ready")
    yield

    if app.state.kafka_producer:
        await app.state.kafka_producer.stop()
    log.info("biometric_service_stopped")


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="SENTINEL — Biometric Service",
    description="Passive behavioural biometrics & bot detection",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

Instrumentator().instrument(app).expose(app, endpoint="/metrics")


# ── WebSocket principal ────────────────────────────────────────────────────────

@app.websocket("/biometric/ws/{session_id}")
async def biometric_websocket(websocket: WebSocket, session_id: str):
    """
    WebSocket consommé par le frontend React.
    Le client envoie des batches JSON d'événements comportementaux.
    Le serveur répond avec le score bot en temps réel.

    Format message entrant :
    {
      "keystrokes":   [ { "key": "a", "dwell_ms": 85, "flight_ms": 110, "timestamp_ms": 1234 } ],
      "mouse_moves":  [ { "x": 320, "y": 240, "speed_px_ms": 1.2, "angle_deg": 45, "timestamp_ms": 1235 } ],
      "mouse_clicks": [ { "x": 100, "y": 200, "button": "left", "time_since_last_click_ms": 800, "timestamp_ms": 1300 } ],
      "scrolls":      [ { "delta_y": -120, "speed": 2.5, "timestamp_ms": 1400 } ],
      "user_id":        "user-uuid",        // optionnel
      "transaction_id": "tx-uuid"           // optionnel, pour lier au score ML
    }
    """
    manager: ConnectionManager = app.state.ws_manager
    store: SessionStore        = app.state.session_store
    detector: BotDetector      = app.state.detector

    await manager.connect(session_id, websocket)
    store.get_or_create(session_id)

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"error": "invalid_json"})
                continue

            # Extraire les événements
            keystrokes   = data.get("keystrokes", [])
            mouse_moves  = data.get("mouse_moves", [])
            mouse_clicks = data.get("mouse_clicks", [])
            scrolls      = data.get("scrolls", [])
            user_id      = data.get("user_id")
            tx_id        = data.get("transaction_id")

            total_new = len(keystrokes) + len(mouse_moves) + len(mouse_clicks) + len(scrolls)
            if total_new == 0:
                await websocket.send_json({"status": "no_events"})
                continue

            # Récupérer l'historique de la session pour scorer sur l'ensemble
            session = store.get_or_create(session_id)
            all_keystrokes   = session["keystrokes"]   + keystrokes
            all_mouse_moves  = session["mouse_moves"]  + mouse_moves
            all_mouse_clicks = session["mouse_clicks"] + mouse_clicks
            all_scrolls      = session["scrolls"]      + scrolls

            # Scorer si assez d'événements
            total_events = len(all_keystrokes) + len(all_mouse_moves) + len(all_mouse_clicks) + len(all_scrolls)

            if total_events >= settings.min_events_for_scoring:
                score_result = detector.score(
                    all_keystrokes, all_mouse_moves, all_mouse_clicks, all_scrolls
                )
            else:
                score_result = {
                    "bot_score": 0.0,
                    "heuristic_score": 0.0,
                    "isolation_forest_score": 0.0,
                    "confidence": 0.0,
                    "signals": {},
                    "events_analyzed": total_events,
                }

            # Mettre à jour le store
            store.update(session_id, {
                "keystrokes": keystrokes,
                "mouse_moves": mouse_moves,
                "mouse_clicks": mouse_clicks,
                "scrolls": scrolls,
            }, score_result)

            is_bot = score_result["bot_score"] >= settings.bot_threshold

            # Publier sur Kafka si score significatif
            if app.state.kafka_producer and score_result["confidence"] > 0.3:
                try:
                    await app.state.kafka_producer.send_and_wait(
                        settings.kafka_topic_biometric,
                        {
                            "event":          "biometric_scored",
                            "session_id":     session_id,
                            "user_id":        user_id,
                            "transaction_id": tx_id,
                            "bot_score":      score_result["bot_score"],
                            "is_bot":         is_bot,
                            "confidence":     score_result["confidence"],
                            "signals":        score_result["signals"],
                            "ts":             datetime.now(timezone.utc).isoformat(),
                        },
                    )
                except Exception as e:
                    log.warning("biometric_kafka_publish_failed", error=str(e))

            # Répondre au client
            response = {
                "session_id":     session_id,
                "bot_score":      score_result["bot_score"],
                "is_bot_suspected": is_bot,
                "confidence":     score_result["confidence"],
                "events_analyzed": total_events,
                "signals":        score_result["signals"],
                "scored_at":      datetime.now(timezone.utc).isoformat(),
            }

            if is_bot:
                log.warning("bot_detected",
                            session_id=session_id,
                            score=score_result["bot_score"],
                            signals=list(score_result["signals"].keys()))

            await websocket.send_json(response)

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        log.error("ws_error", session_id=session_id, error=str(e))
        manager.disconnect(session_id)


# ── REST endpoints ─────────────────────────────────────────────────────────────

@app.get("/biometric/score/{session_id}", response_model=BiometricScore)
async def get_score(session_id: str):
    """Retourne le dernier score bot d'une session (appelé par le Transaction Engine)."""
    store: SessionStore = app.state.session_store
    session = store.get(session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    total = (len(session["keystrokes"]) + len(session["mouse_moves"]) +
             len(session["mouse_clicks"]) + len(session["scrolls"]))

    return BiometricScore(
        session_id=session_id,
        bot_score=session["bot_score"],
        is_bot_suspected=session["is_bot_suspected"],
        confidence=min(1.0, total / 50.0),
        signals={},
        events_analyzed=total,
        scored_at=datetime.fromisoformat(session["last_update"]),
    )


@app.get("/biometric/sessions", response_model=list[SessionStats])
async def list_sessions():
    """Liste toutes les sessions actives avec leurs stats."""
    store: SessionStore = app.state.session_store
    sessions = store.all_stats()
    return [
        SessionStats(
            session_id=s["session_id"],
            total_events=s["total_events"],
            keystroke_count=s["keystroke_count"],
            mouse_move_count=s["mouse_move_count"],
            mouse_click_count=s["mouse_click_count"],
            scroll_count=s["scroll_count"],
            bot_score=s["bot_score"],
            is_bot_suspected=s["is_bot_suspected"],
            last_update=datetime.fromisoformat(s["last_update"]),
        )
        for s in sessions
    ]


class TestPayload(BaseModel):
    profile: str = "human"   # "human" | "bot"


@app.post("/biometric/test")
async def test_scoring(payload: TestPayload):
    """
    Teste le scoring avec un profil synthétique.
    Utile pour valider le service sans frontend.
    """
    import numpy as np
    rng = np.random.default_rng()

    if payload.profile == "bot":
        keystrokes = [
            {"dwell_ms": 50.0 + rng.normal(0, 0.5),
             "flight_ms": 80.0 + rng.normal(0, 0.3),
             "timestamp_ms": i * 130.0}
            for i in range(20)
        ]
        mouse_moves = [
            {"speed_px_ms": 12.0, "angle_deg": float(i % 5),
             "timestamp_ms": i * 50.0}
            for i in range(30)
        ]
        mouse_clicks = [
            {"x": 100.0 + rng.normal(0, 0.2), "y": 200.0 + rng.normal(0, 0.2),
             "time_since_last_click_ms": 200.0,
             "timestamp_ms": i * 400.0}
            for i in range(5)
        ]
        scrolls = [
            {"speed": 20.0 + rng.normal(0, 0.1), "delta_y": -120.0,
             "timestamp_ms": i * 100.0}
            for i in range(10)
        ]
    else:  # human
        keystrokes = [
            {"dwell_ms": float(rng.normal(80, 20)),
             "flight_ms": float(rng.normal(120, 40)),
             "timestamp_ms": i * float(rng.normal(200, 50))}
            for i in range(20)
        ]
        mouse_moves = [
            {"speed_px_ms": float(rng.normal(2.5, 1.0)),
             "angle_deg": float(rng.uniform(0, 360)),
             "timestamp_ms": i * 80.0}
            for i in range(30)
        ]
        mouse_clicks = [
            {"x": float(rng.normal(300, 50)), "y": float(rng.normal(400, 80)),
             "time_since_last_click_ms": float(rng.normal(600, 200)),
             "timestamp_ms": i * 1000.0}
            for i in range(5)
        ]
        scrolls = [
            {"speed": float(rng.normal(3.0, 1.5)), "delta_y": -120.0,
             "timestamp_ms": i * 300.0}
            for i in range(10)
        ]

    detector: BotDetector = app.state.detector
    result = detector.score(keystrokes, mouse_moves, mouse_clicks, scrolls)

    return {
        "profile_tested": payload.profile,
        "bot_score":      result["bot_score"],
        "is_bot":         result["bot_score"] >= settings.bot_threshold,
        "confidence":     result["confidence"],
        "signals":        result["signals"],
        "heuristic_score":         result["heuristic_score"],
        "isolation_forest_score":  result["isolation_forest_score"],
    }


@app.get("/health")
async def health():
    return {
        "status":          "ok",
        "active_sessions": app.state.ws_manager.active_count,
        "bot_threshold":   settings.bot_threshold,
        "kafka_ready":     app.state.kafka_producer is not None,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.service_port, reload=False)
