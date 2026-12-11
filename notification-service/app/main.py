import json
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from kafka import KafkaConsumer

from .config import settings
from .notifier import handle_kafka_event

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("notification-service")


def start_consumer(stop_event: threading.Event) -> threading.Thread:
    def _run():
        while not stop_event.is_set():
            consumer = None
            try:
                consumer = KafkaConsumer(
                    "auth.login.otp",
                    "transaction.completed",
                    "fraud.detected",
                    "transaction.otp.generated",
                    "transaction.refunded",
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    group_id="notification-service-group",
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                    consumer_timeout_ms=1000,
                )
                logger.info("Kafka consumer subscribed to notification topics")
                while not stop_event.is_set():
                    for msg in consumer:
                        if stop_event.is_set():
                            break
                        try:
                            handle_kafka_event(msg.topic, msg.value)
                        except Exception as exc:
                            logger.error("Error handling notification topic %s: %s", msg.topic, exc)
            except Exception as exc:
                if not stop_event.is_set():
                    logger.warning("Notification Kafka consumer reconnecting after error: %s", exc)
                    stop_event.wait(3)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass

    thread = threading.Thread(target=_run, name="notification-kafka-consumer", daemon=True)
    thread.start()
    return thread


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = threading.Event()
    start_consumer(stop_event)
    logger.info("Notification Service started on port 8085")
    yield
    stop_event.set()


app = FastAPI(title="Notification Service", version="2.0.0", lifespan=lifespan)


@app.get("/health")
@app.get("/actuator/health")
def health():
    return {"status": "UP", "service": "notification-service"}
