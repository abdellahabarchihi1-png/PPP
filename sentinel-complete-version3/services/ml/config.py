from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    service_name: str = "sentinel-ml-service"
    service_port: int = 8004

    database_url: str = "postgresql+asyncpg://sentinel:sentinel_secret_2026@postgres:5432/sentinel_db"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic_transactions: str = "transactions"
    kafka_group_id: str = "ml-service-group"

    model_path: str = "/app/models"
    shap_enabled: bool = True
    retrain_min_samples: int = 1000

    fraud_threshold_low: float = 0.40
    fraud_threshold_high: float = 0.75
    fraud_threshold_critical: float = 0.90

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()
