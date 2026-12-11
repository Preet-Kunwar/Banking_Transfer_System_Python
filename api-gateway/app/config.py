from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    jwt_secret: str
    internal_gateway_secret: str
    spring_data_redis_host: str = "localhost"
    spring_data_redis_port: int = 6379
    account_service_url: str = "http://localhost:8081"
    transaction_service_url: str = "http://localhost:8082"
    rate_limit_per_second: int = 30


settings = Settings()
