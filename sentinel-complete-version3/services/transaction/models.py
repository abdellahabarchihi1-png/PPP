from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, String, Float, Boolean, DateTime, Numeric, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB, INET
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.sql import func


# ─────────────────────────────────────────
#  SQLAlchemy ORM
# ─────────────────────────────────────────

class Base(DeclarativeBase):
    pass


class TransactionORM(Base):
    __tablename__ = "transactions"

    id               = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    external_id      = Column(String(255), unique=True, nullable=True)
    account_from     = Column(String(100), nullable=False)
    account_to       = Column(String(100), nullable=False)
    amount           = Column(Numeric(15, 2), nullable=False)
    currency         = Column(String(3), default="EUR")
    transaction_type = Column(String(50))
    ip_address       = Column(INET)
    country          = Column(String(2))
    device_id        = Column(String(255))
    channel          = Column(String(20))
    fraud_score      = Column(Float)
    risk_level       = Column(String(10))
    status           = Column(String(20), default="pending")
    biometric_score  = Column(Float)
    is_bot           = Column(Boolean, default=False)
    metadata_        = Column("metadata", JSONB, default=dict)
    processed_at     = Column(DateTime(timezone=True))
    created_at       = Column(DateTime(timezone=True), server_default=func.now())


# ─────────────────────────────────────────
#  Schémas Pydantic — Entrée
# ─────────────────────────────────────────

class TransactionCreate(BaseModel):
    external_id:      Optional[str]   = None
    account_from:     str             = Field(..., min_length=3, max_length=100)
    account_to:       str             = Field(..., min_length=3, max_length=100)
    amount:           float           = Field(..., gt=0, le=1_000_000)
    currency:         str             = Field(default="EUR", max_length=3)
    transaction_type: Optional[str]   = Field(default="transfer")
    ip_address:       Optional[str]   = None
    country:          Optional[str]   = Field(default=None, max_length=2)
    device_id:        Optional[str]   = None
    channel:          Optional[str]   = Field(default="web")
    metadata:         Optional[dict]  = Field(default_factory=dict)

    @field_validator("account_from", "account_to")
    @classmethod
    def accounts_must_differ(cls, v, info):
        # validé en cross-field dans le router
        return v

    @field_validator("currency")
    @classmethod
    def currency_uppercase(cls, v):
        return v.upper()


# ─────────────────────────────────────────
#  Schémas Pydantic — Sortie
# ─────────────────────────────────────────

class FraudExplanation(BaseModel):
    top_features:     list[dict]
    explanation_text: str
    model_version:    str


class TransactionResponse(BaseModel):
    id:               UUID
    external_id:      Optional[str]
    account_from:     str
    account_to:       str
    amount:           float
    currency:         str
    fraud_score:      Optional[float]
    risk_level:       Optional[str]
    status:           str
    biometric_score:  Optional[float]
    is_bot:           bool
    explanation:      Optional[FraudExplanation] = None
    created_at:       datetime

    class Config:
        from_attributes = True


class TransactionStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(validated|blocked|reviewing)$")
    reason: Optional[str] = None


class TransactionListResponse(BaseModel):
    total:        int
    page:         int
    page_size:    int
    transactions: list[TransactionResponse]


# ─────────────────────────────────────────
#  Schémas Kafka
# ─────────────────────────────────────────

class KafkaTransactionEvent(BaseModel):
    event_type:   str = "transaction.created"
    transaction_id: str
    account_from: str
    account_to:   str
    amount:       float
    currency:     str
    country:      Optional[str]
    ip_address:   Optional[str]
    device_id:    Optional[str]
    channel:      Optional[str]
    metadata:     dict = {}
    timestamp:    str


class KafkaAlertEvent(BaseModel):
    event_type:     str = "alert.created"
    transaction_id: str
    fraud_score:    float
    risk_level:     str
    account_from:   str
    amount:         float
    currency:       str
    timestamp:      str
