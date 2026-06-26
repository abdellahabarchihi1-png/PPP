from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class PredictRequest(BaseModel):
    transaction_id: str
    amount: float
    source_account: str
    destination_account: str
    country: str
    hour_utc: int = Field(ge=0, le=23)
    is_international: bool = False
    merchant_category: Optional[str] = None
    # Enrichissement biométrique (optionnel)
    biometric_score: Optional[float] = Field(None, ge=0.0, le=1.0)


class ShapExplanation(BaseModel):
    feature: str
    value: float
    contribution: float
    description: str


class PredictResponse(BaseModel):
    transaction_id: str
    fraud_score: float = Field(ge=0.0, le=1.0)
    risk_level: str  # low | medium | high | critical
    model_used: str  # random_forest | xgboost | ensemble | fallback
    shap_explanations: list[ShapExplanation] = []
    prediction_ms: float
    predicted_at: datetime


class TrainRequest(BaseModel):
    force: bool = False


class TrainResponse(BaseModel):
    status: str
    samples_used: int
    accuracy: float
    auc_roc: float
    trained_at: datetime


class ModelInfo(BaseModel):
    version: str
    trained_at: Optional[datetime]
    samples_trained: int
    accuracy: float
    auc_roc: float
    features: list[str]
