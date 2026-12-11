from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    spring_kafka_bootstrap_servers: str = "localhost:9092"
    account_service_url: str = "http://localhost:8081"
    internal_gateway_secret: str

    spring_mail_host: str = "live.smtp.mailtrap.io"
    spring_mail_port: int = 587
    spring_mail_username: str = "api"
    spring_mail_password: str = ""
    spring_mail_from: str = "noreply@banking.local"


settings = Settings()
