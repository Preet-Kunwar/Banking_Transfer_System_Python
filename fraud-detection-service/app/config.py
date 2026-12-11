from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    spring_data_redis_host: str = "localhost"
    spring_data_redis_port: int = 6379
    spring_kafka_bootstrap_servers: str = "localhost:9092"
    account_service_url: str = "http://localhost:8081"
    internal_gateway_secret: str

    fraud_max_transactions_per_minute: int = 5
    fraud_suspicious_amount_multiplier: float = 3.0
    fraud_max_balance_percentage: float = 0.90


settings = Settings()
