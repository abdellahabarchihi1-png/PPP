import json
from datetime import datetime, timezone
from typing import Any
from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
from aiokafka.errors import KafkaError
import structlog

from config import get_settings

log = structlog.get_logger()
settings = get_settings()

# ─────────────────────────────────────────
#  Singletons (initialisés au démarrage)
# ─────────────────────────────────────────
_producer: AIOKafkaProducer | None = None


async def get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            # Fiabilité : attendre l'ack de tous les réplicas
            acks="all",
            # Retry automatique
            retry_backoff_ms=500,
            request_timeout_ms=10_000,
            # Compression pour les gros volumes
            compression_type="gzip",
        )
        await _producer.start()
        log.info("kafka_producer_started", servers=settings.kafka_bootstrap_servers)
    return _producer


async def close_producer():
    global _producer
    if _producer:
        await _producer.stop()
        _producer = None
        log.info("kafka_producer_stopped")


# ─────────────────────────────────────────
#  Publish helpers
# ─────────────────────────────────────────

async def publish_transaction_event(transaction_id: str, payload: dict) -> bool:
    """
    Publie un événement sur le topic `transactions`.
    Clé = transaction_id pour garantir l'ordre par transaction.
    """
    try:
        producer = await get_producer()
        payload["timestamp"] = datetime.now(timezone.utc).isoformat()
        payload["event_type"] = "transaction.created"

        await producer.send_and_wait(
            topic=settings.kafka_topic_transactions,
            key=transaction_id,
            value=payload,
        )
        log.info("kafka_event_published",
                 topic=settings.kafka_topic_transactions,
                 transaction_id=transaction_id)
        return True

    except KafkaError as e:
        log.error("kafka_publish_error", error=str(e), transaction_id=transaction_id)
        return False


async def publish_alert_event(transaction_id: str, payload: dict) -> bool:
    """
    Publie une alerte sur le topic `alerts` si le score dépasse le seuil.
    """
    try:
        producer = await get_producer()
        payload["timestamp"] = datetime.now(timezone.utc).isoformat()
        payload["event_type"] = "alert.fraud_detected"

        await producer.send_and_wait(
            topic=settings.kafka_topic_alerts,
            key=transaction_id,
            value=payload,
        )
        log.info("kafka_alert_published",
                 topic=settings.kafka_topic_alerts,
                 transaction_id=transaction_id,
                 fraud_score=payload.get("fraud_score"))
        return True

    except KafkaError as e:
        log.error("kafka_alert_error", error=str(e), transaction_id=transaction_id)
        return False


# ─────────────────────────────────────────
#  Consumer biometric-events
# ─────────────────────────────────────────

async def consume_biometric_events(update_callback):
    """
    Consomme le topic `biometric-events` pour enrichir
    les transactions avec les scores biométriques.
    Tourne en arrière-plan (asyncio.create_task).
    """
    consumer = AIOKafkaConsumer(
        settings.kafka_topic_biometric,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-biometric",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
        enable_auto_commit=True,
    )
    await consumer.start()
    log.info("kafka_biometric_consumer_started")

    try:
        async for msg in consumer:
            try:
                event: dict = msg.value
                tx_id = event.get("transaction_id")
                bot_score = event.get("bot_score", 0.0)
                is_bot = event.get("is_bot", False)

                if tx_id:
                    await update_callback(tx_id, bot_score, is_bot)
                    log.debug("biometric_event_processed",
                              transaction_id=tx_id,
                              bot_score=bot_score)

            except Exception as e:
                log.error("biometric_event_error", error=str(e))
    finally:
        await consumer.stop()
        log.info("kafka_biometric_consumer_stopped")
