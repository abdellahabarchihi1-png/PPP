"""
SENTINEL — Alert Service
Kafka consumer → Email (SendGrid) / SMS (Twilio) / Push (Firebase)
Port 8006
"""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import httpx
import structlog
from fastapi import FastAPI
from aiokafka import AIOKafkaConsumer
from pydantic import BaseModel
from pydantic_settings import BaseSettings
from prometheus_fastapi_instrumentator import Instrumentator

log = structlog.get_logger()


# ── Config ────────────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    service_port: int = 8006
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic_alerts: str = "alerts"
    kafka_group_id: str = "alert-service-group"

    # Email — SendGrid
    smtp_host: str = "smtp.sendgrid.net"
    smtp_port: int = 587
    smtp_user: str = "apikey"
    smtp_password: str = ""
    email_from: str = "sentinel@yourbank.io"
    email_enabled: bool = False   # True si smtp_password configuré

    # SMS — Twilio
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_from: str = "+1234567890"
    sms_enabled: bool = False

    # Push — Firebase FCM
    firebase_server_key: str = ""
    push_enabled: bool = False

    # Seuils par canal
    email_min_score: float = 0.60
    sms_min_score: float = 0.75
    push_min_score: float = 0.60
    critical_score: float = 0.90

    class Config:
        env_file = ".env"


settings = Settings()

# Active les canaux automatiquement si credentials fournis
if settings.smtp_password:
    settings.email_enabled = True
if settings.twilio_auth_token and settings.twilio_account_sid:
    settings.sms_enabled = True
if settings.firebase_server_key:
    settings.push_enabled = True


# ── Schémas ────────────────────────────────────────────────────────────────────

class AlertPayload(BaseModel):
    alert_id: str
    transaction_id: str
    fraud_score: float
    risk_level: str
    amount: float
    source_account: str
    destination_account: str
    country: str
    shap_top_reason: Optional[str] = None
    created_at: str


class DispatchResult(BaseModel):
    alert_id: str
    channels_attempted: list[str]
    channels_succeeded: list[str]
    channels_failed: list[str]


# ── Email Templates ────────────────────────────────────────────────────────────

def build_email_html(alert: AlertPayload) -> str:
    risk_color = {
        "critical": "#dc2626",
        "high":     "#ea580c",
        "medium":   "#d97706",
        "low":      "#16a34a",
    }.get(alert.risk_level, "#6b7280")

    return f"""
<!DOCTYPE html>
<html>
<body style="font-family: Arial, sans-serif; background: #f3f4f6; padding: 20px;">
  <div style="max-width: 600px; margin: 0 auto; background: white;
              border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">

    <div style="background: {risk_color}; padding: 20px; color: white;">
      <h1 style="margin: 0; font-size: 20px;">
        🚨 SENTINEL FRAUD ALERT — {alert.risk_level.upper()}
      </h1>
      <p style="margin: 4px 0 0; opacity: 0.9;">Score: {alert.fraud_score:.0%}</p>
    </div>

    <div style="padding: 24px;">
      <table style="width: 100%; border-collapse: collapse;">
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px 0; color: #6b7280; width: 40%;">Transaction ID</td>
          <td style="padding: 8px 0; font-weight: 600;">{alert.transaction_id}</td>
        </tr>
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px 0; color: #6b7280;">Montant</td>
          <td style="padding: 8px 0; font-weight: 600;">{alert.amount:,.2f} €</td>
        </tr>
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px 0; color: #6b7280;">Compte source</td>
          <td style="padding: 8px 0;">{alert.source_account}</td>
        </tr>
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px 0; color: #6b7280;">Compte destination</td>
          <td style="padding: 8px 0;">{alert.destination_account}</td>
        </tr>
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px 0; color: #6b7280;">Pays</td>
          <td style="padding: 8px 0;">{alert.country}</td>
        </tr>
        {"" if not alert.shap_top_reason else f'''
        <tr>
          <td style="padding: 8px 0; color: #6b7280;">Raison principale</td>
          <td style="padding: 8px 0; color: {risk_color}; font-style: italic;">
            {alert.shap_top_reason}
          </td>
        </tr>'''}
      </table>

      <div style="margin-top: 24px; padding: 16px; background: #fef2f2;
                  border-radius: 6px; border-left: 4px solid {risk_color};">
        <p style="margin: 0; color: #7f1d1d; font-size: 14px;">
          <strong>Action requise :</strong> Connectez-vous au Dashboard SOC pour valider
          ou bloquer cette transaction immédiatement.
        </p>
      </div>

      <p style="margin-top: 20px; color: #9ca3af; font-size: 12px;">
        Détecté le {alert.created_at} — SENTINEL-FRAUD-SOC v2
      </p>
    </div>
  </div>
</body>
</html>
"""


def build_sms_text(alert: AlertPayload) -> str:
    return (
        f"[SENTINEL] ALERTE {alert.risk_level.upper()} | "
        f"Tx: {alert.transaction_id[:8]}... | "
        f"Montant: {alert.amount:,.0f}€ | "
        f"Score: {alert.fraud_score:.0%} | "
        f"Pays: {alert.country} | "
        f"Vérifiez le dashboard SOC immédiatement."
    )


# ── Dispatchers ───────────────────────────────────────────────────────────────

async def send_email(alert: AlertPayload, recipients: list[str]) -> bool:
    """Envoie un email HTML via SMTP (SendGrid)."""
    try:
        import aiosmtplib

        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[SENTINEL] 🚨 Alerte {alert.risk_level.upper()} — Score {alert.fraud_score:.0%}"
        msg["From"] = settings.email_from
        msg["To"] = ", ".join(recipients)
        msg.attach(MIMEText(build_email_html(alert), "html"))

        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            start_tls=True,
        )
        log.info("email_sent", alert_id=alert.alert_id, recipients=len(recipients))
        return True
    except Exception as e:
        log.error("email_failed", alert_id=alert.alert_id, error=str(e))
        return False


async def send_sms(alert: AlertPayload, phone_numbers: list[str]) -> bool:
    """Envoie un SMS via Twilio."""
    try:
        text = build_sms_text(alert)
        auth = (settings.twilio_account_sid, settings.twilio_auth_token)
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"

        async with httpx.AsyncClient(auth=auth, timeout=10.0) as client:
            tasks = [
                client.post(url, data={
                    "From": settings.twilio_phone_from,
                    "To": phone,
                    "Body": text,
                })
                for phone in phone_numbers
            ]
            responses = await asyncio.gather(*tasks, return_exceptions=True)

        success = all(
            not isinstance(r, Exception) and r.status_code in (200, 201)
            for r in responses
        )
        log.info("sms_sent", alert_id=alert.alert_id,
                 count=len(phone_numbers), success=success)
        return success
    except Exception as e:
        log.error("sms_failed", alert_id=alert.alert_id, error=str(e))
        return False


async def send_push(alert: AlertPayload, tokens: list[str]) -> bool:
    """Envoie une notification Push via Firebase FCM."""
    try:
        payload = {
            "registration_ids": tokens,
            "notification": {
                "title": f"🚨 Alerte Fraude — {alert.risk_level.upper()}",
                "body": (
                    f"Transaction {alert.transaction_id[:8]}… | "
                    f"{alert.amount:,.0f}€ | Score {alert.fraud_score:.0%}"
                ),
                "icon": "sentinel_icon",
                "sound": "alert_sound",
            },
            "data": {
                "alert_id": alert.alert_id,
                "transaction_id": alert.transaction_id,
                "fraud_score": str(alert.fraud_score),
                "risk_level": alert.risk_level,
            },
            "priority": "high",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://fcm.googleapis.com/fcm/send",
                headers={
                    "Authorization": f"key={settings.firebase_server_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            success = resp.status_code == 200
        log.info("push_sent", alert_id=alert.alert_id, success=success)
        return success
    except Exception as e:
        log.error("push_failed", alert_id=alert.alert_id, error=str(e))
        return False


# ── Dispatch orchestration ────────────────────────────────────────────────────

# En production, ces listes viendraient de la DB (comptes SOC + préférences)
ANALYST_EMAILS = ["analyst@sentinel.io", "soc-team@sentinel.io"]
ANALYST_PHONES = ["+33600000001", "+33600000002"]
ANALYST_FCM_TOKENS: list[str] = []   # À remplir en prod


async def dispatch_alert(alert: AlertPayload) -> DispatchResult:
    """
    Dispatche une alerte vers tous les canaux configurés selon le score.
    """
    attempted: list[str] = []
    succeeded: list[str] = []
    failed: list[str] = []

    async def try_channel(name: str, coro):
        attempted.append(name)
        ok = await coro
        (succeeded if ok else failed).append(name)

    tasks = []

    # Email — dès score >= seuil
    if settings.email_enabled and alert.fraud_score >= settings.email_min_score:
        tasks.append(try_channel("email", send_email(alert, ANALYST_EMAILS)))

    # SMS — uniquement high/critical
    if settings.sms_enabled and alert.fraud_score >= settings.sms_min_score:
        tasks.append(try_channel("sms", send_sms(alert, ANALYST_PHONES)))

    # Push — dès score >= seuil
    if settings.push_enabled and alert.fraud_score >= settings.push_min_score and ANALYST_FCM_TOKENS:
        tasks.append(try_channel("push", send_push(alert, ANALYST_FCM_TOKENS)))

    if tasks:
        await asyncio.gather(*tasks)
    else:
        # Mode mock : juste logger
        log.info("alert_dispatched_mock",
                 alert_id=alert.alert_id,
                 score=alert.fraud_score,
                 risk=alert.risk_level,
                 channels_skipped="no_credentials_configured")

    return DispatchResult(
        alert_id=alert.alert_id,
        channels_attempted=attempted,
        channels_succeeded=succeeded,
        channels_failed=failed,
    )


# ── Kafka consumer ─────────────────────────────────────────────────────────────

async def kafka_consumer_loop():
    consumer = AIOKafkaConsumer(
        settings.kafka_topic_alerts,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_group_id,
        auto_offset_reset="latest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    for attempt in range(10):
        try:
            await consumer.start()
            log.info("alert_kafka_consumer_started")
            break
        except Exception as e:
            log.warning("alert_kafka_retry", attempt=attempt + 1, error=str(e))
            await asyncio.sleep(5)
    else:
        log.error("alert_kafka_failed_to_start")
        return

    # Stats en mémoire
    stats = {"total": 0, "dispatched": 0, "errors": 0}

    try:
        async for msg in consumer:
            raw = msg.value
            try:
                alert = AlertPayload(
                    alert_id=raw.get("alert_id", str(uuid.uuid4())),
                    transaction_id=raw.get("transaction_id", ""),
                    fraud_score=float(raw.get("fraud_score", 0)),
                    risk_level=raw.get("risk_level", "high"),
                    amount=float(raw.get("amount", 0)),
                    source_account=raw.get("source_account", ""),
                    destination_account=raw.get("destination_account", ""),
                    country=raw.get("country", ""),
                    shap_top_reason=raw.get("shap_top_reason"),
                    created_at=raw.get("created_at", datetime.now(timezone.utc).isoformat()),
                )
                stats["total"] += 1
                result = await dispatch_alert(alert)
                stats["dispatched"] += 1

                log.info("alert_processed",
                         alert_id=alert.alert_id,
                         risk=alert.risk_level,
                         score=alert.fraud_score,
                         succeeded=result.channels_succeeded,
                         failed=result.channels_failed)

            except Exception as e:
                stats["errors"] += 1
                log.error("alert_processing_error", error=str(e), raw=str(raw)[:200])

    except asyncio.CancelledError:
        pass
    finally:
        await consumer.stop()
        log.info("alert_consumer_stopped", **stats)


# ── App ────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("alert_service_starting",
             email=settings.email_enabled,
             sms=settings.sms_enabled,
             push=settings.push_enabled)

    kafka_task = asyncio.create_task(kafka_consumer_loop())
    app.state.kafka_task = kafka_task
    app.state.stats = {"total": 0, "dispatched": 0, "errors": 0}

    log.info("alert_service_ready")
    yield

    kafka_task.cancel()
    log.info("alert_service_stopped")


app = FastAPI(title="SENTINEL — Alert Service", version="2.0.0", lifespan=lifespan)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


# ── Endpoints ──────────────────────────────────────────────────────────────────

@app.post("/alerts/test")
async def test_alert(risk_level: str = "high", score: float = 0.87):
    """Envoie une alerte de test sur tous les canaux configurés."""
    test_alert_payload = AlertPayload(
        alert_id=f"test-{uuid.uuid4()}",
        transaction_id=f"TEST-{uuid.uuid4().hex[:8].upper()}",
        fraud_score=score,
        risk_level=risk_level,
        amount=15000.0,
        source_account="TEST-ACC-001",
        destination_account="TEST-ACC-002",
        country="NG",
        shap_top_reason="Montant +400% vs moyenne, pays à risque élevé, heure inhabituelle",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    result = await dispatch_alert(test_alert_payload)
    return {"status": "sent", "result": result.model_dump()}


@app.get("/alerts/config")
async def get_config():
    """Retourne la configuration active des canaux."""
    return {
        "channels": {
            "email": {
                "enabled": settings.email_enabled,
                "min_score": settings.email_min_score,
                "smtp_host": settings.smtp_host,
            },
            "sms": {
                "enabled": settings.sms_enabled,
                "min_score": settings.sms_min_score,
            },
            "push": {
                "enabled": settings.push_enabled,
                "min_score": settings.push_min_score,
            },
        },
        "thresholds": {
            "email": settings.email_min_score,
            "sms": settings.sms_min_score,
            "push": settings.push_min_score,
            "critical": settings.critical_score,
        },
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "channels": {
            "email": settings.email_enabled,
            "sms": settings.sms_enabled,
            "push": settings.push_enabled,
        },
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.service_port, reload=False)
