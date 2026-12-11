import json
import logging
import threading
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

import redis
from fastapi import FastAPI
from kafka import KafkaConsumer, KafkaProducer

from .config import settings
from .fraud_engine import check_transaction

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("fraud-detection-service")

_producer: Optional[KafkaProducer] = None
_redis_client: Optional[redis.Redis] = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis(
            host=settings.spring_data_redis_host,
            port=settings.spring_data_redis_port,
            decode_responses=True,
        )
    return _redis_client


def publish_event(topic: str, key: str, payload: Dict[str, Any]) -> None:
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
    _producer.send(topic, key=key, value=payload)
    _producer.flush(timeout=5)


def start_consumer(stop_event: threading.Event) -> threading.Thread:
    def _run():
        while not stop_event.is_set():
            consumer = None
            try:
                consumer = KafkaConsumer(
                    "transaction.initiated",
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    group_id="fraud-detection-group",
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                    consumer_timeout_ms=1000,
                )
                logger.info("Kafka consumer subscribed to transaction.initiated")
                while not stop_event.is_set():
                    for msg in consumer:
                        if stop_event.is_set():
                            break
                        try:
                            check_transaction(msg.value, get_redis(), publish_event)
                        except Exception as exc:
                            logger.error("Error in fraud detection: %s", exc)
            except Exception as exc:
                if not stop_event.is_set():
                    logger.warning("Fraud Kafka consumer reconnecting after error: %s", exc)
                    stop_event.wait(3)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass

    thread = threading.Thread(target=_run, name="fraud-kafka-consumer", daemon=True)
    thread.start()
    return thread


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = threading.Event()
    start_consumer(stop_event)
    logger.info("Fraud Detection Service started on port 8084")
    yield
    stop_event.set()


app = FastAPI(title="Fraud Detection Service", version="2.0.0", lifespan=lifespan)


@app.get("/health")
@app.get("/actuator/health")
def health():
    return {"status": "UP", "service": "fraud-detection-service"}
