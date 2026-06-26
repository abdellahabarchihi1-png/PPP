"""
SENTINEL — ML Service
Random Forest + XGBoost + SHAP
Port 8004
"""
import asyncio
import structlog
from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from config import get_settings
from router import router
from ml_engine import MLEngine

log = structlog.get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ──────────────────────────────────────────────────────────────
    log.info("ml_service_starting", port=settings.service_port)

    # Charger / créer les modèles ML
    app.state.ml_engine = MLEngine(
        model_path=settings.model_path,
        shap_enabled=settings.shap_enabled,
    )
    log.info("ml_engine_ready",
             version=app.state.ml_engine.metadata.get("version"),
             shap=app.state.ml_engine.shap_enabled)

    # DB (optionnel — pour le réentraînement)
    app.state.db = None
    try:
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        engine = create_async_engine(settings.database_url, echo=False)
        app.state.db = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        log.info("database_connected")
    except Exception as e:
        log.warning("database_unavailable", error=str(e))

    # Consumer Kafka (écoute topic transactions pour réentraînement auto)
    kafka_task = asyncio.create_task(_kafka_consumer(app.state.ml_engine, app))

    yield

    # ── Shutdown ─────────────────────────────────────────────────────────────
    kafka_task.cancel()
    log.info("ml_service_stopped")


async def _kafka_consumer(engine: MLEngine, app: FastAPI):
    """
    Consomme le topic 'transactions' et déclenche un retrain conditionnel.

    Logique :
    - Toutes les RETRAIN_EVERY transactions labellisées (blocked/validated),
      on tente un retrain si on a assez de données.
    - On compare le nouvel AUC au précédent : on ne remplace les modèles
      que si le nouvel AUC est >= ancien AUC - RETRAIN_AUC_TOLERANCE.
    - Un verrou asyncio empêche deux retrains simultanés.
    """
    from aiokafka import AIOKafkaConsumer
    import json

    # ── Paramètres du retrain automatique ────────────────────────────────────
    RETRAIN_EVERY       = 5_000   # déclencher après N transactions labelisées
    RETRAIN_AUC_TOLERANCE = 0.02  # accepter si nouvel AUC >= ancien - 2%

    consumer = AIOKafkaConsumer(
        settings.kafka_topic_transactions,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_group_id,
        auto_offset_reset="latest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    retries = 0
    while retries < 10:
        try:
            await consumer.start()
            log.info("kafka_consumer_started")
            break
        except Exception as e:
            retries += 1
            log.warning("kafka_connect_retry", attempt=retries, error=str(e))
            await asyncio.sleep(5)

    if retries >= 10:
        log.error("kafka_consumer_failed_to_start")
        return

    tx_count      = 0
    labeled_count = 0           # transactions avec status blocked/validated
    retrain_lock  = asyncio.Lock()

    try:
        async for msg in consumer:
            tx = msg.value
            tx_count += 1

            # Comptabiliser les transactions labellisées (exploitables pour retrain)
            if tx.get("status") in ("blocked", "validated"):
                labeled_count += 1

            if tx_count % 500 == 0:
                log.info("kafka_transactions_consumed",
                         total=tx_count, labeled=labeled_count)

            # ── Déclenchement conditionnel du retrain ─────────────────────────
            if (labeled_count > 0
                    and labeled_count % RETRAIN_EVERY == 0
                    and not retrain_lock.locked()):

                async with retrain_lock:
                    log.info("auto_retrain_triggered",
                             labeled_count=labeled_count,
                             tx_count=tx_count)

                    # Récupérer l'AUC actuel avant retrain
                    auc_before = engine.metadata.get("auc_roc", 0.0)

                    db_session = app.state.db
                    if db_session is None:
                        log.warning("auto_retrain_skipped_no_db")
                        continue

                    try:
                        async with db_session() as session:
                            result = await engine.retrain(
                                session,
                                min_samples=settings.retrain_min_samples,
                            )

                        if result.get("status") == "skipped":
                            log.info("auto_retrain_skipped", reason=result.get("reason"))
                            continue

                        auc_after = result.get("auc_roc", 0.0)

                        # ── Validation : on garde le nouveau modèle seulement
                        #    si l'AUC ne chute pas trop par rapport à l'ancien
                        if auc_after >= auc_before - RETRAIN_AUC_TOLERANCE:
                            log.info("auto_retrain_accepted",
                                     auc_before=auc_before,
                                     auc_after=auc_after,
                                     samples=result.get("samples_used"))
                        else:
                            # AUC trop faible → recharger les anciens modèles
                            log.warning("auto_retrain_rejected_auc_drop",
                                        auc_before=auc_before,
                                        auc_after=auc_after)
                            engine._load_models()   # rechargement depuis disque

                    except Exception as e:
                        log.error("auto_retrain_error", error=str(e))

    except asyncio.CancelledError:
        pass
    finally:
        await consumer.stop()
        log.info("kafka_consumer_stopped", total=tx_count, labeled=labeled_count)


app = FastAPI(
    title="SENTINEL — ML Service",
    description="Random Forest + XGBoost + SHAP fraud scoring",
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="")

Instrumentator().instrument(app).expose(app, endpoint="/metrics")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.service_port, reload=False)