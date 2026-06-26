from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Service
    service_port: int = 8002
    service_name: str = "sentinel-transaction"

    # Base de données
    database_url: str = "postgresql+asyncpg://sentinel:sentinel_secret_2026@postgres:5432/sentinel_db"

    # Kafka
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic_transactions: str = "transactions"
    kafka_topic_alerts: str = "alerts"
    kafka_topic_biometric: str = "biometric-events"
    kafka_group_id: str = "transaction-consumers"

    # Redis
    redis_url: str = "redis://:redis_secret_2026@redis:6379/1"

    # ML Service
    ml_service_url: str = "http://ml-service:8004"
    ml_timeout_seconds: int = 5

    # JWT (validation uniquement, émis par auth-service)
    jwt_secret: str = "jwt_super_secret_sentinel_2026"
    jwt_algorithm: str = "HS256"

    # Seuils de risque
    fraud_threshold_low: float = 0.40
    fraud_threshold_medium: float = 0.60
    fraud_threshold_high: float = 0.75
    fraud_threshold_critical: float = 0.90

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()


