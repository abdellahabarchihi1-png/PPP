from fastapi import APIRouter, HTTPException, Request, Depends
from datetime import datetime, timezone
import structlog

from models import PredictRequest, PredictResponse, TrainRequest, TrainResponse, ModelInfo
from config import get_settings

log = structlog.get_logger()
router = APIRouter()


def get_engine(request: Request):
    return request.app.state.ml_engine


# ── POST /predict ──────────────────────────────────────────────────────────────

@router.post("/predict", response_model=PredictResponse)
async def predict(req: PredictRequest, engine=Depends(get_engine)):
    """
    Prédit le score de fraude d'une transaction.
    Appelé par le Transaction Engine.
    """
    try:
        result = engine.predict(
            transaction_id=req.transaction_id,
            amount=req.amount,
            hour=req.hour_utc,
            country=req.country,
            source=req.source_account,
            dest=req.destination_account,
            merchant_cat=req.merchant_category,
            biometric_score=req.biometric_score,
        )
        log.info("prediction_done",
                 tx_id=req.transaction_id,
                 score=result["fraud_score"],
                 risk=result["risk_level"],
                 ms=result["prediction_ms"])
        return PredictResponse(**result)
    except Exception as e:
        log.error("prediction_failed", tx_id=req.transaction_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Prediction failed: {e}")


# ── POST /predict/batch ────────────────────────────────────────────────────────

@router.post("/predict/batch")
async def predict_batch(requests: list[PredictRequest], engine=Depends(get_engine)):
    """Prédiction par lot (max 100 transactions)."""
    if len(requests) > 100:
        raise HTTPException(status_code=400, detail="Max 100 transactions per batch")

    results = []
    for req in requests:
        result = engine.predict(
            transaction_id=req.transaction_id,
            amount=req.amount,
            hour=req.hour_utc,
            country=req.country,
            source=req.source_account,
            dest=req.destination_account,
            merchant_cat=req.merchant_category,
            biometric_score=req.biometric_score,
        )
        results.append(result)
    return {"predictions": results, "count": len(results)}


# ── POST /train ────────────────────────────────────────────────────────────────

@router.post("/train", response_model=TrainResponse)
async def train(req: TrainRequest, request: Request, engine=Depends(get_engine)):
    """Déclenche le réentraînement des modèles."""
    settings = get_settings()
    db = request.app.state.db

    if db is None:
        raise HTTPException(status_code=503, detail="Database not available")

    result = await engine.retrain(db, min_samples=settings.retrain_min_samples)

    if result.get("status") == "skipped":
        raise HTTPException(status_code=422, detail=result["reason"])

    return TrainResponse(
        status=result["status"],
        samples_used=result["samples_used"],
        accuracy=result["accuracy"],
        auc_roc=result["auc_roc"],
        trained_at=datetime.fromisoformat(result["trained_at"]),
    )


# ── GET /model/info ────────────────────────────────────────────────────────────

@router.get("/model/info", response_model=ModelInfo)
async def model_info(engine=Depends(get_engine)):
    """Retourne les métadonnées du modèle actif."""
    meta = engine.metadata
    trained_at = None
    if meta.get("trained_at"):
        trained_at = datetime.fromisoformat(meta["trained_at"])

    return ModelInfo(
        version=meta.get("version", "unknown"),
        trained_at=trained_at,
        samples_trained=meta.get("samples_trained", 0),
        accuracy=meta.get("accuracy", 0.0),
        auc_roc=meta.get("auc_roc", 0.0),
        features=meta.get("features", []),
    )


# ── GET /health ────────────────────────────────────────────────────────────────

@router.get("/health")
async def health(engine=Depends(get_engine)):
    return {
        "status": "ok",
        "model_loaded": engine.rf_model is not None,
        "shap_enabled": engine.shap_enabled,
        "model_version": engine.metadata.get("version", "unknown"),
    }
