import httpx
import structlog
from datetime import datetime, timezone

from config import get_settings

log = structlog.get_logger()
settings = get_settings()

# ── Constantes de fallback (calibrées sur IEEE-CIS) ───────────────────────────
# Utilisées si Redis est indisponible ou si le compte n'a pas d'historique.
AMOUNT_MEAN_DEFAULT = 135.0
AMOUNT_STD_DEFAULT  = 213.0

# Fenêtre glissante pour le profil client (30 derniers jours en secondes)
PROFILE_TTL_SECONDS = 30 * 24 * 3600   # 30 jours
PROFILE_MIN_TX      = 5                 # nb min de tx pour utiliser le profil


# ── Profil client Redis ───────────────────────────────────────────────────────

async def get_account_profile(account_id: str) -> dict:
    """
    Récupère les stats rolling (moyenne, std, count) d'un compte depuis Redis.
    Clé Redis : profile:{account_id}  → hash {mean, std, count}

    Retourne les constantes par défaut si Redis est indisponible
    ou si le compte n'a pas encore assez d'historique.
    """
    try:
        from database import get_redis
        redis = await get_redis()
        raw = await redis.hgetall(f"profile:{account_id}")

        if raw and int(raw.get("count", 0)) >= PROFILE_MIN_TX:
            return {
                "mean":  float(raw["mean"]),
                "std":   max(float(raw["std"]), 1.0),   # std minimum 1 pour éviter /0
                "count": int(raw["count"]),
                "source": "redis",
            }
    except Exception as e:
        log.warning("redis_profile_unavailable", account=account_id, error=str(e))

    return {
        "mean":  AMOUNT_MEAN_DEFAULT,
        "std":   AMOUNT_STD_DEFAULT,
        "count": 0,
        "source": "default",
    }


async def update_account_profile(account_id: str, amount: float):
    """
    Met à jour le profil rolling d'un compte après chaque transaction.
    Utilise une moyenne et variance incrémentales (algorithme de Welford)
    pour éviter de stocker toutes les transactions.

    Welford (update incrémental) :
        count += 1
        delta  = x - mean
        mean  += delta / count
        delta2 = x - mean
        M2    += delta * delta2
        std    = sqrt(M2 / count)
    """
    try:
        from database import get_redis
        redis = await get_redis()
        key = f"profile:{account_id}"

        raw = await redis.hgetall(key)
        count = int(raw.get("count", 0))
        mean  = float(raw.get("mean",  AMOUNT_MEAN_DEFAULT))
        m2    = float(raw.get("m2",    0.0))

        # Welford update
        count  += 1
        delta   = amount - mean
        mean   += delta / count
        delta2  = amount - mean
        m2     += delta * delta2
        std     = (m2 / count) ** 0.5 if count > 1 else AMOUNT_STD_DEFAULT

        await redis.hset(key, mapping={
            "mean":  round(mean, 4),
            "std":   round(std, 4),
            "m2":    round(m2, 4),
            "count": count,
        })
        await redis.expire(key, PROFILE_TTL_SECONDS)

    except Exception as e:
        log.warning("redis_profile_update_failed", account=account_id, error=str(e))


def _risk_level(score: float) -> str:
    if score >= settings.fraud_threshold_critical:
        return "critical"
    if score >= settings.fraud_threshold_high:
        return "high"
    if score >= settings.fraud_threshold_medium:
        return "medium"
    if score >= settings.fraud_threshold_low:
        return "low"
    return "low"


async def score_transaction(transaction_data: dict) -> dict:
    """
    Appelle le ML Service pour obtenir un score de fraude + explication SHAP.
    En cas d'échec (timeout, service down), utilise un score de fallback
    basé sur des règles simples pour ne pas bloquer le flux.
    """
    payload = {
        "transaction_id": transaction_data["transaction_id"],
        "amount":         transaction_data["amount"],
        "currency":       transaction_data.get("currency", "EUR"),
        "account_from":   transaction_data["account_from"],
        "account_to":     transaction_data["account_to"],
        "country":        transaction_data.get("country"),
        "ip_address":     transaction_data.get("ip_address"),
        "channel":        transaction_data.get("channel", "web"),
        "hour_of_day":    datetime.now(timezone.utc).hour,
        "day_of_week":    datetime.now(timezone.utc).weekday(),
        "metadata":       transaction_data.get("metadata", {}),
    }

    try:
        async with httpx.AsyncClient(timeout=settings.ml_timeout_seconds) as client:
            response = await client.post(
                f"{settings.ml_service_url}/predict",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()

            fraud_score = result.get("fraud_score", 0.0)
            return {
                "fraud_score": fraud_score,
                "risk_level":  _risk_level(fraud_score),
                "explanation": result.get("explanation"),
                "model_version": result.get("model_version", "unknown"),
                "source": "ml-service",
            }

    except httpx.TimeoutException:
        log.warning("ml_service_timeout", transaction_id=payload["transaction_id"])
        return _fallback_score(transaction_data)

    except httpx.HTTPStatusError as e:
        log.error("ml_service_http_error",
                  status=e.response.status_code,
                  transaction_id=payload["transaction_id"])
        return _fallback_score(transaction_data)

    except Exception as e:
        log.error("ml_service_error",
                  error=str(e),
                  transaction_id=payload["transaction_id"])
        return _fallback_score(transaction_data)


def _fallback_score(data: dict) -> dict:
    """
    Scoring de secours basé sur des règles métier simples.
    Activé uniquement si le ML Service est indisponible.
    """
    score = 0.0
    reasons = []

    # Montant suspect (> 10 000 €)
    if data.get("amount", 0) > 10_000:
        score += 0.25
        reasons.append("Montant élevé (> 10 000 €)")

    # Pays à risque (liste simplifiée)
    high_risk_countries = {"XX", "YY"}  # À compléter avec vraie liste
    if data.get("country") in high_risk_countries:
        score += 0.30
        reasons.append(f"Pays à risque : {data['country']}")

    # Heure inhabituelles (2h–5h)
    hour = datetime.now(timezone.utc).hour
    if 2 <= hour <= 5:
        score += 0.15
        reasons.append("Heure inhabituelle (2h-5h UTC)")

    # Même compte source/destination
    if data.get("account_from") == data.get("account_to"):
        score += 0.50
        reasons.append("Compte source = compte destination")

    score = min(score, 1.0)

    return {
        "fraud_score":   score,
        "risk_level":    _risk_level(score),
        "explanation": {
            "top_features": [{"name": r, "contribution": 0.0} for r in reasons],
            "explanation_text": "Score calculé par règles de secours (ML service indisponible)",
            "model_version": "fallback-rules-v1",
        } if reasons else None,
        "model_version": "fallback-rules-v1",
        "source": "fallback",
    }