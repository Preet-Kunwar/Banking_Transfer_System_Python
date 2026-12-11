from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    spring_datasource_username: str = "root"
    mysql_root_password: str = "root"
    account_db_name: str = "account_db"

    spring_data_redis_host: str = "localhost"
    spring_data_redis_port: int = 6379
    spring_kafka_bootstrap_servers: str = "localhost:9092"
    transaction_service_url: str = "http://localhost:8082"

    jwt_secret: str
    jwt_expiration_ms: int = 3600000
    internal_gateway_secret: str

    admin_bootstrap_enabled: bool = True
    admin_username: str = "admin"
    admin_email: str = "admin@banking.local"
    admin_full_name: str = "System Administrator"
    admin_password: str = ""

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.spring_datasource_username}:{self.mysql_root_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.account_db_name}"
        )


settings = Settings()
