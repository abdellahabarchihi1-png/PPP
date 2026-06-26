from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    service_name: str = "sentinel-biometric-service"
    service_port: int = 8003

    redis_url: str = "redis://:redis_secret_2026@redis:6379/2"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic_biometric: str = "biometric-events"

    # Durée de vie d'une session biométrique en Redis (secondes)
    session_ttl_seconds: int = 3600

    # Seuil bot : score >= cette valeur → suspect bot
    bot_threshold: float = 0.70

    # Fenêtre d'analyse (nb d'événements minimum avant scoring)
    min_events_for_scoring: int = 10

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()
