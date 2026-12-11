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
    transaction_db_name: str = "transaction_db"

    spring_data_redis_host: str = "localhost"
    spring_data_redis_port: int = 6379
    spring_kafka_bootstrap_servers: str = "localhost:9092"
    account_service_url: str = "http://localhost:8081"
    internal_gateway_secret: str

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.spring_datasource_username}:{self.mysql_root_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.transaction_db_name}"
        )


settings = Settings()
