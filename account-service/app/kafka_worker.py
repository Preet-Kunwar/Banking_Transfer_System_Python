import json
import logging
import threading
from decimal import Decimal
from typing import Any, Dict, Optional

from kafka import KafkaConsumer, KafkaProducer

from .config import settings
from .database import SessionLocal
from .services.account_service import activate_account, block_account, credit_balance, suspend_account

logger = logging.getLogger("account-service.kafka")

_producer: Optional[KafkaProducer] = None
_producer_lock = threading.Lock()


def get_producer() -> KafkaProducer:
    global _producer
    if _producer is None:
        with _producer_lock:
            if _producer is None:
                _producer = KafkaProducer(
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                    key_serializer=lambda k: k.encode("utf-8") if k else None,
                )
    return _producer


def publish_event(topic: str, key: str, payload: Dict[str, Any]) -> None:
    try:
        producer = get_producer()
        producer.send(topic, key=key, value=payload)
        producer.flush(timeout=5)
    except Exception as exc:
        logger.error("Failed to publish Kafka event to %s: %s", topic, exc)


def start_consumer(stop_event: threading.Event) -> threading.Thread:
    def _run():
        while not stop_event.is_set():
            consumer = None
            try:
                consumer = KafkaConsumer(
                    "transaction.completed",
                    "fraud.detected",
                    "verification.required",
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    group_id="account-service-group",
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                    consumer_timeout_ms=1000,
                )
                logger.info("Kafka consumer subscribed to transaction.completed, fraud.detected, verification.required")
                while not stop_event.is_set():
                    for msg in consumer:
                        if stop_event.is_set():
                            break
                        _handle_message(msg.topic, msg.value)
            except Exception as exc:
                if not stop_event.is_set():
                    logger.warning("Account Kafka consumer reconnecting after error: %s", exc)
                    stop_event.wait(3)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass

    thread = threading.Thread(target=_run, name="account-kafka-consumer", daemon=True)
    thread.start()
    return thread


def _handle_message(topic: str, payload: Dict[str, Any]) -> None:
    db = SessionLocal()
    try:
        if topic == "transaction.completed":
            receiver = payload.get("receiverAccountNumber")
            amount = Decimal(str(payload.get("amount")))
            logger.info("Kafka transaction.completed -> crediting %s amount %s", receiver, amount)
            credit_balance(db, receiver, amount)
        elif topic == "fraud.detected":
            account_number = payload.get("accountNumber")
            logger.info("Kafka fraud.detected -> blocking account %s", account_number)
            block_account(db, account_number)
        elif topic == "verification.required":
            account_number = payload.get("accountNumber")
            logger.info("Kafka verification.required -> suspending account %s", account_number)
            suspend_account(db, account_number)
    except Exception as exc:
        logger.error("Error handling Kafka topic %s: %s", topic, exc)
    finally:
        db.close()
